package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.YFSUserExit;
import com.yantra.yfs.japi.xml.XMLUtil;
import com.yantra.framework.logging.Logger;
import com.yantra.framework.logging.LoggerFactory;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.*;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * INVGetDemandCorrectionsUE - Fetch reservations from e-Commerce REST API
 * and sync them into Sterling as OPEN_ORDER demand for Aurora warehouse.
 * 
 * Scenario: Corrupted local reservations are replaced by authoritative data
 * from e-Commerce system for orders placed in the last 7 days.
 */
public class DemandCorrectionsFromECommerceUE implements YFSUserExit {
    
    private static final Logger logger = LoggerFactory.getLogger(DemandCorrectionsFromECommerceUE.class);
    
    // Configuration (should be externalized to property file)
    private static final String ECOMMERCE_API_BASE_URL = "https://ecommerce.example.com/api/v1";
    private static final String ECOMMERCE_API_KEY = "your-api-key"; // Use secure vault in production
    private static final String AURORA_NODE_ID = "AURORA_WAREHOUSE";
    private static final String DEMAND_TYPE = "OPEN_ORDER";  // Type of demand being ingested
    private static final int DAYS_LOOKBACK = 7;
    
    @Override
    public void setProperties() {
        // Initialize properties if needed
    }
    
    /**
     * Main entry point called by getATP when demand corrections are needed
     * 
     * Input XML structure:
     * <DemandCorrection>
     *   <ShipNode>AURORA_WAREHOUSE</ShipNode>
     *   <ItemID>SKU123</ItemID>
     *   <OrganizationCode>Aurora</OrganizationCode>
     * </DemandCorrection>
     * 
     * Output XML structure:
     * <DemandList>
     *   <Demand ItemID="SKU123" Quantity="5" DemandType="OPEN_ORDER"
     *           DemandShipDate="2024-12-20" ShipNode="AURORA_WAREHOUSE" />
     *   ...
     * </DemandList>
     */
    @Override
    public Document invoke(YFSEnvironment env, Document inputDoc) throws YFSException {
        try {
            logger.info("DemandCorrectionsFromECommerceUE: Starting demand sync from e-Commerce");
            
            Element inputRoot = inputDoc.getDocumentElement();
            String nodeId = XMLUtil.getString(inputRoot, "ShipNode");
            String itemId = XMLUtil.getString(inputRoot, "ItemID");
            String organizationCode = XMLUtil.getString(inputRoot, "OrganizationCode");
            
            logger.debug("Input - NodeID: " + nodeId + ", ItemID: " + itemId + 
                        ", OrgCode: " + organizationCode);
            
            // Validate inputs
            if (isEmpty(nodeId) || isEmpty(organizationCode)) {
                throw new YFSException("Missing mandatory fields: ShipNode, OrganizationCode");
            }
            
            // Only process Aurora warehouse
            if (!nodeId.equals(AURORA_NODE_ID)) {
                logger.warn("Node " + nodeId + " is not AURORA_WAREHOUSE. Skipping corrections.");
                return buildEmptyResponseDocument();
            }
            
            // Step 1: Fetch reservations from e-Commerce REST API
            List<ECommerceReservation> reservations = fetchReservationsFromEcommerce(itemId);
            
            if (reservations.isEmpty()) {
                logger.info("No reservations found in e-Commerce for item: " + itemId);
                return buildEmptyResponseDocument();
            }
            
            // Step 2: Transform e-Commerce reservations to Sterling demand records
            Document demandDoc = transformToSterlingDemand(reservations, nodeId, organizationCode, env);
            
            logger.info("Successfully processed " + reservations.size() + 
                       " e-Commerce reservations as demand corrections");
            
            return demandDoc;
            
        } catch (YFSException yfsEx) {
            logger.error("YFSException in DemandCorrectionsFromECommerceUE: " + yfsEx.getMessage(), yfsEx);
            throw yfsEx;
        } catch (Exception ex) {
            logger.error("Exception in DemandCorrectionsFromECommerceUE: " + ex.getMessage(), ex);
            throw new YFSException("Demand corrections processing failed: " + ex.getMessage(), ex);
        }
    }
    
    /**
     * Fetch active reservations from e-Commerce REST API for the last 7 days
     * API Response expected format:
     * {
     *   "reservations": [
     *     {
     *       "reservation_id": "RES12345",
     *       "sku": "SKU123",
     *       "quantity": 5,
     *       "customer_id": "CUST001",
     *       "order_date": "2024-12-15T10:30:00Z",
     *       "promised_ship_date": "2024-12-20",
     *       "order_status": "PENDING"
     *     }
     *   ]
     * }
     */
    private List<ECommerceReservation> fetchReservationsFromEcommerce(String itemId) throws Exception {
        List<ECommerceReservation> reservations = new ArrayList<>();
        
        try {
            // Build API URL with query parameters
            Date sevenDaysAgo = getDateDaysAgo(DAYS_LOOKBACK);
            String apiUrl = buildECommerceApiUrl(itemId, sevenDaysAgo);
            
            logger.debug("Fetching from e-Commerce API: " + apiUrl);
            
            // Make HTTP GET request
            URL url = new URL(apiUrl);
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("GET");
            conn.setRequestProperty("Authorization", "Bearer " + ECOMMERCE_API_KEY);
            conn.setRequestProperty("Content-Type", "application/json");
            conn.setRequestProperty("Accept", "application/json");
            conn.setConnectTimeout(10000);
            conn.setReadTimeout(10000);
            
            int responseCode = conn.getResponseCode();
            
            if (responseCode != HttpURLConnection.HTTP_OK) {
                logger.error("e-Commerce API returned status code: " + responseCode);
                BufferedReader errorReader = new BufferedReader(
                    new InputStreamReader(conn.getErrorStream()));
                String errorLine;
                StringBuilder errorResponse = new StringBuilder();
                while ((errorLine = errorReader.readLine()) != null) {
                    errorResponse.append(errorLine);
                }
                errorReader.close();
                throw new Exception("e-Commerce API error (status " + responseCode + "): " + errorResponse.toString());
            }
            
            // Read response
            BufferedReader reader = new BufferedReader(new InputStreamReader(conn.getInputStream()));
            String line;
            StringBuilder responseBody = new StringBuilder();
            while ((line = reader.readLine()) != null) {
                responseBody.append(line);
            }
            reader.close();
            conn.disconnect();
            
            // Parse JSON response
            JSONObject responseJson = new JSONObject(responseBody.toString());
            JSONArray reservationArray = responseJson.getJSONArray("reservations");
            
            for (int i = 0; i < reservationArray.length(); i++) {
                JSONObject resJson = reservationArray.getJSONObject(i);
                
                ECommerceReservation res = new ECommerceReservation();
                res.setReservationId(resJson.getString("reservation_id"));
                res.setSku(resJson.getString("sku"));
                res.setQuantity(resJson.getLong("quantity"));
                res.setCustomerId(resJson.getString("customer_id"));
                res.setOrderDate(resJson.getString("order_date"));
                res.setPromisedShipDate(resJson.getString("promised_ship_date"));
                res.setOrderStatus(resJson.getString("order_status"));
                
                // Only include active reservations (PENDING, CONFIRMED, not CANCELLED, not FULFILLED)
                if ("PENDING".equals(res.getOrderStatus()) || "CONFIRMED".equals(res.getOrderStatus())) {
                    reservations.add(res);
                    logger.debug("Added reservation: " + res.getReservationId() + 
                               " SKU: " + res.getSku() + " Qty: " + res.getQuantity());
                }
            }
            
        } catch (Exception e) {
            logger.error("Error fetching reservations from e-Commerce API: " + e.getMessage(), e);
            throw new Exception("Failed to fetch e-Commerce reservations: " + e.getMessage(), e);
        }
        
        return reservations;
    }
    
    /**
     * Transform e-Commerce reservations into Sterling demand records
     * Each reservation becomes an OPEN_ORDER demand record
     */
    private Document transformToSterlingDemand(List<ECommerceReservation> reservations,
                                               String nodeId, String organizationCode,
                                               YFSEnvironment env) throws Exception {
        
        DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
        DocumentBuilder db = dbf.newDocumentBuilder();
        Document demandDoc = db.newDocument();
        
        Element demandListRoot = demandDoc.createElement("DemandList");
        demandDoc.appendChild(demandListRoot);
        
        for (ECommerceReservation reservation : reservations) {
            Element demandElement = demandDoc.createElement("Demand");
            
            // Map e-Commerce reservation fields to Sterling demand structure
            demandElement.setAttribute("ItemID", reservation.getSku());
            demandElement.setAttribute("Quantity", String.valueOf(reservation.getQuantity()));
            demandElement.setAttribute("DemandType", DEMAND_TYPE);  // OPEN_ORDER
            demandElement.setAttribute("ShipNode", nodeId);
            demandElement.setAttribute("OrganizationCode", organizationCode);
            
            // Ship date = promised delivery date from e-Commerce
            demandElement.setAttribute("DemandShipDate", reservation.getPromisedShipDate());
            
            // Reference fields for traceability
            demandElement.setAttribute("DemandReferenceType", "ECOMMERCE_RESERVATION");
            demandElement.setAttribute("DemandReference", reservation.getReservationId());
            
            // Additional context (optional but useful for debugging)
            demandElement.setAttribute("CustomerId", reservation.getCustomerId());
            demandElement.setAttribute("SourceSystem", "ECOMMERCE");
            demandElement.setAttribute("CreatedDate", new SimpleDateFormat("yyyy-MM-dd HH:mm:ss").format(new Date()));
            
            demandListRoot.appendChild(demandElement);
            
            logger.debug("Created demand record for reservation: " + reservation.getReservationId());
        }
        
        return demandDoc;
    }
    
    /**
     * Build e-Commerce API URL with filters for ItemID and date range
     */
    private String buildECommerceApiUrl(String itemId, Date fromDate) throws Exception {
        SimpleDateFormat isoFormat = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");
        isoFormat.setTimeZone(TimeZone.getTimeZone("UTC"));
        String fromDateStr = isoFormat.format(fromDate);
        String toDateStr = isoFormat.format(new Date());  // Today
        
        StringBuilder url = new StringBuilder(ECOMMERCE_API_BASE_URL);
        url.append("/reservations?status=PENDING,CONFIRMED");
        
        if (!isEmpty(itemId)) {
            url.append("&sku=").append(itemId);
        }
        
        url.append("&created_from=").append(fromDateStr);
        url.append("&created_to=").append(toDateStr);
        url.append("&page_size=1000");
        
        return url.toString();
    }
    
    /**
     * Get date N days ago (for lookback window)
     */
    private Date getDateDaysAgo(int days) {
        Calendar cal = Calendar.getInstance();
        cal.add(Calendar.DATE, -days);
        return cal.getTime();
    }
    
    /**
     * Build empty response document when no corrections needed
     */
    private Document buildEmptyResponseDocument() throws Exception {
        DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
        DocumentBuilder db = dbf.newDocumentBuilder();
        Document doc = db.newDocument();
        
        Element root = doc.createElement("DemandList");
        doc.appendChild(root);
        
        return doc;
    }
    
    private boolean isEmpty(String value) {
        return value == null || value.trim().isEmpty();
    }
    
    /**
     * Simple POJO for e-Commerce reservation data
     */
    private static class ECommerceReservation {
        private String reservationId;
        private String sku;
        private long quantity;
        private String customerId;
        private String orderDate;
        private String promisedShipDate;
        private String orderStatus;
        
        // Getters and Setters
        public String getReservationId() { return reservationId; }
        public void setReservationId(String id) { this.reservationId = id; }
        
        public String getSku() { return sku; }
        public void setSku(String sku) { this.sku = sku; }
        
        public long getQuantity() { return quantity; }
        public void setQuantity(long qty) { this.quantity = qty; }
        
        public String getCustomerId() { return customerId; }
        public void setCustomerId(String id) { this.customerId = id; }
        
        public String getOrderDate() { return orderDate; }
        public void setOrderDate(String date) { this.orderDate = date; }
        
        public String getPromisedShipDate() { return promisedShipDate; }
        public void setPromisedShipDate(String date) { this.promisedShipDate = date; }
        
        public String getOrderStatus() { return orderStatus; }
        public void setOrderStatus(String status) { this.orderStatus = status; }
    }
}