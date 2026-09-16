package com.sterling.ue.inventory;

import com.sterlingcommerce.baseutil.BaseException;
import com.sterlingcommerce.engine.xmlapi.XMLApi;
import com.sterlingcommerce.engine.xmlapi.XMLApiHelper;
import com.sterlingcommerce.uejava.UEAPIHelper;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

import java.io.StringWriter;
import java.time.Instant;
import java.util.*;

public class DemandCorrectionUE {

    private XMLApi xmlApi;
    private UEAPIHelper ueAPIHelper;
    private static final String ECOMMERCE_API_URL = "https://api.ecommerce.example.com/demands";
    private static final int RESERVATION_EXPIRY_DAYS = 7;

    public DemandCorrectionUE(XMLApi xmlApi, UEAPIHelper ueAPIHelper) {
        this.xmlApi = xmlApi;
        this.ueAPIHelper = ueAPIHelper;
    }

    /**
     * Main orchestration method to fetch e-Commerce demands and apply corrections
     */
    public void processDemandCorrections() throws BaseException {
        try {
            // Step 1: Fetch demands from e-Commerce REST API
            List<EcommerceDemand> ecommerceDemands = fetchEcommerceDemands();

            // Step 2: Fetch current Aurora reservations
            Map<String, AuroraReservation> auroraReservations = fetchAuroraReservations();

            // Step 3: Identify all correction types
            List<ReservationCorrection> quantityCorrections = identifyQuantityMismatches(
                    ecommerceDemands, auroraReservations);
            List<ReservationCorrection> expiredCorrections = identifyExpiredReservations(
                    auroraReservations);
            List<ReservationCorrection> duplicateCorrections = identifyDuplicateReservations(
                    auroraReservations);

            // Step 4: Consolidate all corrections
            List<ReservationCorrection> allCorrections = new ArrayList<>();
            allCorrections.addAll(quantityCorrections);
            allCorrections.addAll(expiredCorrections);
            allCorrections.addAll(duplicateCorrections);

            // Step 5: Apply corrections immediately to inventory reservations
            applyCorrectionsToInventory(allCorrections);

        } catch (Exception e) {
            throw new BaseException("Error processing demand corrections: " + e.getMessage(), e);
        }
    }

    /**
     * Fetch demands from e-Commerce REST API
     */
    private List<EcommerceDemand> fetchEcommerceDemands() throws Exception {
        List<EcommerceDemand> demands = new ArrayList<>();

        // Simulated REST API call - replace with actual HTTP client implementation
        String apiResponse = callEcommerceAPI();
        demands = parseEcommerceDemandResponse(apiResponse);

        ueAPIHelper.logInfo("Fetched " + demands.size() + " demands from e-Commerce API");
        return demands;
    }

    /**
     * Call e-Commerce REST API and return response
     */
    private String callEcommerceAPI() throws Exception {
        // Placeholder for actual HTTP REST call
        // In production, use HttpClient or similar
        String response = "<?xml version=\"1.0\"?>" +
                "<demands>" +
                "<demand id=\"D001\" sku=\"SKU001\" quantity=\"50\" orderId=\"ORD001\" />" +
                "<demand id=\"D002\" sku=\"SKU002\" quantity=\"30\" orderId=\"ORD002\" />" +
                "<demand id=\"D003\" sku=\"SKU001\" quantity=\"20\" orderId=\"ORD003\" />" +
                "</demands>";
        return response;
    }

    /**
     * Parse e-Commerce API response and convert to domain objects
     */
    private List<EcommerceDemand> parseEcommerceDemandResponse(String xmlResponse) throws Exception {
        List<EcommerceDemand> demands = new ArrayList<>();
        Document doc = XMLApiHelper.parseXMLString(xmlResponse);
        NodeList demandNodes = doc.getElementsByTagName("demand");

        for (int i = 0; i < demandNodes.getLength(); i++) {
            Element demandElement = (Element) demandNodes.item(i);
            EcommerceDemand demand = new EcommerceDemand(
                    demandElement.getAttribute("id"),
                    demandElement.getAttribute("sku"),
                    Integer.parseInt(demandElement.getAttribute("quantity")),
                    demandElement.getAttribute("orderId"),
                    Instant.now()
            );
            demands.add(demand);
        }

        return demands;
    }

    /**
     * Fetch current Aurora store reservations
     */
    private Map<String, AuroraReservation> fetchAuroraReservations() throws BaseException {
        Map<String, AuroraReservation> reservations = new HashMap<>();

        try {
            Document getReservationsDoc = createGetReservationsInput();
            Document response = xmlApi.executeApi(getReservationsDoc);
            reservations = parseAuroraReservations(response);

            ueAPIHelper.logInfo("Fetched " + reservations.size() + " reservations from Aurora");
            return reservations;

        } catch (Exception e) {
            throw new BaseException("Error fetching Aurora reservations: " + e.getMessage(), e);
        }
    }

    /**
     * Create getInventoryReservation API input document
     */
    private Document createGetReservationsInput() throws Exception {
        String apiInput = "<?xml version=\"1.0\"?>" +
                "<getInventoryReservation>" +
                "<InventoryReservationList>" +
                "<InventoryReservation>" +
                "</InventoryReservation>" +
                "</InventoryReservationList>" +
                "</getInventoryReservation>";

        return XMLApiHelper.parseXMLString(apiInput);
    }

    /**
     * Parse Aurora reservation response
     */
    private Map<String, AuroraReservation> parseAuroraReservations(Document doc) {
        Map<String, AuroraReservation> reservations = new HashMap<>();
        NodeList reservationNodes = doc.getElementsByTagName("InventoryReservation");

        for (int i = 0; i < reservationNodes.getLength(); i++) {
            Element reservationElement = (Element) reservationNodes.item(i);
            String reservationId = getElementValue(reservationElement, "ReservationID");
            String sku = getElementValue(reservationElement, "SKU");
            int quantity = Integer.parseInt(getElementValue(reservationElement, "Quantity"));
            String createdDate = getElementValue(reservationElement, "CreatedDate");
            String expiryDate = getElementValue(reservationElement, "ExpiryDate");

            AuroraReservation reservation = new AuroraReservation(
                    reservationId, sku, quantity, createdDate, expiryDate
            );
            reservations.put(reservationId, reservation);
        }

        return reservations;
    }

    /**
     * Identify quantity mismatches between e-Commerce demands and Aurora reservations
     */
    private List<ReservationCorrection> identifyQuantityMismatches(
            List<EcommerceDemand> ecommerceDemands,
            Map<String, AuroraReservation> auroraReservations) {

        List<ReservationCorrection> corrections = new ArrayList<>();
        Map<String, Integer> ecommerceQtyBySku = new HashMap<>();

        // Aggregate e-Commerce quantities by SKU
        for (EcommerceDemand demand : ecommerceDemands) {
            ecommerceQtyBySku.put(demand.getSku(),
                    ecommerceQtyBySku.getOrDefault(demand.getSku(), 0) + demand.getQuantity());
        }

        // Compare with Aurora reservations
        for (AuroraReservation reservation : auroraReservations.values()) {
            String sku = reservation.getSku();
            int auroraQty = reservation.getQuantity();
            int ecommerceQty = ecommerceQtyBySku.getOrDefault(sku, 0);

            if (auroraQty != ecommerceQty) {
                ReservationCorrection correction = new ReservationCorrection(
                        reservation.getReservationId(),
                        CorrectionType.QUANTITY_MISMATCH,
                        "Aurora quantity: " + auroraQty + ", e-Commerce quantity: " + ecommerceQty,
                        auroraQty,
                        ecommerceQty
                );
                corrections.add(correction);
                ueAPIHelper.logInfo("Quantity mismatch detected for SKU: " + sku +
                        " | Aurora: " + auroraQty + " | e-Commerce: " + ecommerceQty);
            }
        }

        return corrections;
    }

    /**
     * Identify expired reservations
     */
    private List<ReservationCorrection> identifyExpiredReservations(
            Map<String, AuroraReservation> auroraReservations) {

        List<ReservationCorrection> corrections = new ArrayList<>();
        Instant now = Instant.now();
        Instant expiryThreshold = now.minusSeconds(RESERVATION_EXPIRY_DAYS * 24 * 60 * 60L);

        for (AuroraReservation reservation : auroraReservations.values()) {
            Instant reservationExpiry = Instant.parse(reservation.getExpiryDate());

            if (reservationExpiry.isBefore(expiryThreshold)) {
                ReservationCorrection correction = new ReservationCorrection(
                        reservation.getReservationId(),
                        CorrectionType.EXPIRED_RESERVATION,
                        "Reservation expired on: " + reservation.getExpiryDate(),
                        reservation.getQuantity(),
                        0
                );
                corrections.add(correction);
                ueAPIHelper.logInfo("Expired reservation detected: " + reservation.getReservationId());
            }
        }

        return corrections;
    }

    /**
     * Identify duplicate reservations
     */
    private List<ReservationCorrection> identifyDuplicateReservations(
            Map<String, AuroraReservation> auroraReservations) {

        List<ReservationCorrection> corrections = new ArrayList<>();
        Map<String, List<AuroraReservation>> reservationsByOrderId = new HashMap<>();

        // Group reservations by order ID
        for (AuroraReservation reservation : auroraReservations.values()) {
            String orderId = reservation.getOrderId();
            if (orderId != null && !orderId.isEmpty()) {
                reservationsByOrderId.computeIfAbsent(orderId, k -> new ArrayList<>())
                        .add(reservation);
            }
        }

        // Identify duplicates (multiple reservations for same order)
        for (Map.Entry<String, List<AuroraReservation>> entry : reservationsByOrderId.entrySet()) {
            if (entry.getValue().size() > 1) {
                List<AuroraReservation> duplicates = entry.getValue();
                // Keep first, mark rest as duplicates
                for (int i = 1; i < duplicates.size(); i++) {
                    AuroraReservation duplicate = duplicates.get(i);
                    ReservationCorrection correction = new ReservationCorrection(
                            duplicate.getReservationId(),
                            CorrectionType.DUPLICATE_RESERVATION,
                            "Duplicate of order: " + entry.getKey(),
                            duplicate.getQuantity(),
                            0
                    );
                    corrections.add(correction);
                    ueAPIHelper.logInfo("Duplicate reservation detected: " +
                            duplicate.getReservationId() + " for order: " + entry.getKey());
                }
            }
        }

        return corrections;
    }

    /**
     * Apply all corrections immediately to inventory reservations
     */
    private void applyCorrectionsToInventory(List<ReservationCorrection> corrections)
            throws BaseException {

        int successCount = 0;
        int failureCount = 0;

        for (ReservationCorrection correction : corrections) {
            try {
                if (correction.getType() == CorrectionType.QUANTITY_MISMATCH) {
                    updateReservationQuantity(correction);
                } else if (correction.getType() == CorrectionType.EXPIRED_RESERVATION ||
                        correction.getType() == CorrectionType.DUPLICATE_RESERVATION) {
                    deleteReservation(correction.getReservationId());
                }
                successCount++;
                ueAPIHelper.logInfo("Applied correction for reservation: " +
                        correction.getReservationId());
            } catch (Exception e) {
                failureCount++;
                ueAPIHelper.logWarning("Failed to apply correction for reservation: " +
                        correction.getReservationId() + " - " + e.getMessage());
            }
        }

        ueAPIHelper.logInfo("Demand corrections completed. Applied: " + successCount +
                ", Failed: " + failureCount);
    }

    /**
     * Update reservation quantity in Aurora
     */
    private void updateReservationQuantity(ReservationCorrection correction)
            throws BaseException {

        try {
            Document updateDoc = createUpdateReservationInput(
                    correction.getReservationId(),
                    correction.getCorrectedQuantity()
            );
            Document response = xmlApi.executeApi(updateDoc);
            ueAPIHelper.logInfo("Updated quantity for reservation: " +
                    correction.getReservationId() + " to: " + correction.getCorrectedQuantity());

        } catch (Exception e) {
            throw new BaseException("Error updating reservation quantity: " + e.getMessage(), e);
        }
    }

    /**
     * Create updateInventoryReservation API input document
     */
    private Document createUpdateReservationInput(String reservationId, int quantity)
            throws Exception {

        String apiInput = "<?xml version=\"1.0\"?>" +
                "<updateInventoryReservation>" +
                "<InventoryReservation>" +
                "<ReservationID>" + reservationId + "</ReservationID>" +
                "<Quantity>" + quantity + "</Quantity>" +
                "</InventoryReservation>" +
                "</updateInventoryReservation>";

        return XMLApiHelper.parseXMLString(apiInput);
    }

    /**
     * Delete reservation from Aurora
     */
    private void deleteReservation(String reservationId) throws BaseException {
        try {
            Document deleteDoc = createDeleteReservationInput(reservationId);
            xmlApi.executeApi(deleteDoc);
            ueAPIHelper.logInfo("Deleted reservation: " + reservationId);

        } catch (Exception e) {
            throw new BaseException("Error deleting reservation: " + e.getMessage(), e);
        }
    }

    /**
     * Create deleteInventoryReservation API input document
     */
    private Document createDeleteReservationInput(String reservationId) throws Exception {
        String apiInput = "<?xml version=\"1.0\"?>" +
                "<deleteInventoryReservation>" +
                "<ReservationID>" + reservationId + "</ReservationID>" +
                "</deleteInventoryReservation>";

        return XMLApiHelper.parseXMLString(apiInput);
    }

    /**
     * Helper method to get element text value
     */
    private String getElementValue(Element element, String tagName) {
        NodeList nodeList = element.getElementsByTagName(tagName);
        if (nodeList.getLength() > 0) {
            return nodeList.item(0).getTextContent();
        }
        return "";
    }

    /**
     * Domain object: e-Commerce Demand
     */
    public static class EcommerceDemand {
        private String demandId;
        private String sku;
        private int quantity;
        private String orderId;
        private Instant timestamp;

        public EcommerceDemand(String demandId, String sku, int quantity, String orderId, Instant timestamp) {
            this.demandId = demandId;
            this.sku = sku;
            this.quantity = quantity;
            this.orderId = orderId;
            this.timestamp = timestamp;
        }

        public String getDemandId() { return demandId; }
        public String getSku() { return sku; }
        public int getQuantity() { return quantity; }
        public String getOrderId() { return orderId; }
        public Instant getTimestamp() { return timestamp; }
    }

    /**
     * Domain object: Aurora Reservation
     */
    public static class AuroraReservation {
        private String reservationId;
        private String sku;
        private int quantity;
        private String createdDate;
        private String expiryDate;
        private String orderId;

        public AuroraReservation(String reservationId, String sku, int quantity,
                                 String createdDate, String expiryDate) {
            this.reservationId = reservationId;
            this.sku = sku;
            this.quantity = quantity;
            this.createdDate = createdDate;
            this.expiryDate = expiryDate;
        }

        public String getReservationId() { return reservationId; }
        public String getSku() { return sku; }
        public int getQuantity() { return quantity; }
        public String getCreatedDate() { return createdDate; }
        public String getExpiryDate() { return expiryDate; }
        public String getOrderId() { return orderId; }
    }

    /**
     * Domain object: Reservation Correction
     */
    public static class ReservationCorrection {
        private String reservationId;
        private CorrectionType type;
        private String description;
        private int originalQuantity;
        private int correctedQuantity;

        public ReservationCorrection(String reservationId, CorrectionType type,
                                     String description, int originalQuantity, int correctedQuantity) {
            this.reservationId = reservationId;
            this.type = type;
            this.description = description;
            this.originalQuantity = originalQuantity;
            this.correctedQuantity = correctedQuantity;
        }

        public String getReservationId() { return reservationId; }
        public CorrectionType getType() { return type; }
        public String getDescription() { return description; }
        public int getOriginalQuantity() { return originalQuantity; }
        public int getCorrectedQuantity() { return correctedQuantity; }
    }

    /**
     * Enumeration for correction types
     */
    public enum CorrectionType {
        QUANTITY_MISMATCH("Quantity mismatch between e-Commerce and Aurora"),
        EXPIRED_RESERVATION("Reservation has expired"),
        DUPLICATE_RESERVATION("Duplicate reservation for same order");

        private String description;

        CorrectionType(String description) {
            this.description = description;
        }

        public String getDescription() { return description; }
    }
}