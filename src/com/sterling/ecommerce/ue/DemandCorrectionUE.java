package com.sterling.ecommerce.ue;

import com.ibm.sterling.oms.ue.api.MessageUE;
import com.ibm.sterling.oms.ue.api.UEContext;
import com.ibm.sterling.oms.ue.api.UEResponse;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.logging.Level;
import java.util.logging.Logger;

public class DemandCorrectionUE extends MessageUE {
    
    private static final Logger LOGGER = Logger.getLogger(DemandCorrectionUE.class.getName());
    private static final String ECOMMERCE_API_URL = "https://api.ecommerce.example.com/demands";
    private static final int CONNECT_TIMEOUT = 5000;
    private static final int READ_TIMEOUT = 10000;
    
    @Override
    public UEResponse processUE(UEContext ueContext, Document inXML) {
        UEResponse ueResponse = new UEResponse();
        List<String> validationWarnings = new ArrayList<>();
        
        try {
            LOGGER.info("Starting Demand Correction UE processing");
            
            // Extract demand corrections from input XML
            List<DemandCorrection> demandCorrections = extractDemandCorrections(inXML);
            
            if (demandCorrections.isEmpty()) {
                LOGGER.warning("No demand corrections found in input XML");
                ueResponse.setSuccess(true);
                return ueResponse;
            }
            
            // Validate each demand correction
            for (DemandCorrection correction : demandCorrections) {
                List<String> correctionWarnings = validateDemandCorrection(correction);
                validationWarnings.addAll(correctionWarnings);
            }
            
            // Log all validation warnings
            for (String warning : validationWarnings) {
                LOGGER.warning(warning);
            }
            
            // Apply valid corrections
            List<DemandCorrection> validCorrections = demandCorrections.stream()
                    .filter(DemandCorrection::isValid)
                    .toList();
            
            if (!validCorrections.isEmpty()) {
                // Send to e-Commerce REST API (single attempt, no retry)
                boolean apiSuccess = sendToECommerceAPI(validCorrections);
                
                if (apiSuccess) {
                    LOGGER.info("Successfully sent " + validCorrections.size() + 
                            " demand corrections to e-Commerce API");
                    ueResponse.setSuccess(true);
                } else {
                    LOGGER.severe("Failed to connect to e-Commerce API");
                    ueResponse.setSuccess(false);
                    ueResponse.setErrorDescription("e-Commerce API connection failed");
                }
            } else {
                LOGGER.info("No valid corrections to process after validation");
                ueResponse.setSuccess(true);
            }
            
        } catch (Exception e) {
            LOGGER.log(Level.SEVERE, "Error processing demand corrections", e);
            ueResponse.setSuccess(false);
            ueResponse.setErrorDescription(e.getMessage());
        }
        
        return ueResponse;
    }
    
    /**
     * Extract demand corrections from input XML
     */
    private List<DemandCorrection> extractDemandCorrections(Document inXML) {
        List<DemandCorrection> corrections = new ArrayList<>();
        
        try {
            NodeList correctionNodes = inXML.getElementsByTagName("DemandCorrection");
            
            for (int i = 0; i < correctionNodes.getLength(); i++) {
                Element correctionElement = (Element) correctionNodes.item(i);
                DemandCorrection correction = new DemandCorrection();
                
                correction.setDemandId(getElementValue(correctionElement, "DemandId"));
                correction.setItemId(getElementValue(correctionElement, "ItemId"));
                correction.setQuantity(parseDouble(getElementValue(correctionElement, "Quantity")));
                correction.setCorrectionDate(getElementValue(correctionElement, "CorrectionDate"));
                correction.setLocation(getElementValue(correctionElement, "Location"));
                correction.setReason(getElementValue(correctionElement, "Reason"));
                
                corrections.add(correction);
            }
            
            LOGGER.info("Extracted " + corrections.size() + " demand corrections from XML");
            
        } catch (Exception e) {
            LOGGER.log(Level.SEVERE, "Error extracting demand corrections", e);
        }
        
        return corrections;
    }
    
    /**
     * Validate individual demand correction
     */
    private List<String> validateDemandCorrection(DemandCorrection correction) {
        List<String> warnings = new ArrayList<>();
        
        // Validate Demand ID
        if (correction.getDemandId() == null || correction.getDemandId().trim().isEmpty()) {
            String warning = "Demand correction missing DemandId";
            warnings.add(warning);
            correction.setValid(false);
        }
        
        // Validate Item ID
        if (correction.getItemId() == null || correction.getItemId().trim().isEmpty()) {
            String warning = "Demand correction (DemandId: " + correction.getDemandId() + 
                    ") missing ItemId";
            warnings.add(warning);
            correction.setValid(false);
        }
        
        // Validate Quantity (must be non-negative)
        if (correction.getQuantity() != null) {
            if (correction.getQuantity() < 0) {
                String warning = "Demand correction (DemandId: " + correction.getDemandId() + 
                        ") has negative quantity: " + correction.getQuantity();
                warnings.add(warning);
                correction.setValid(false);
            }
        } else {
            String warning = "Demand correction (DemandId: " + correction.getDemandId() + 
                    ") missing Quantity";
            warnings.add(warning);
            correction.setValid(false);
        }
        
        // Validate Correction Date (must not be in future)
        if (correction.getCorrectionDate() != null && !correction.getCorrectionDate().trim().isEmpty()) {
            try {
                SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd");
                Date correctionDate = sdf.parse(correction.getCorrectionDate());
                Date today = new Date();
                
                if (correctionDate.after(today)) {
                    String warning = "Demand correction (DemandId: " + correction.getDemandId() + 
                            ") has future date: " + correction.getCorrectionDate();
                    warnings.add(warning);
                    correction.setValid(false);
                }
            } catch (Exception e) {
                String warning = "Demand correction (DemandId: " + correction.getDemandId() + 
                        ") has invalid date format: " + correction.getCorrectionDate();
                warnings.add(warning);
                correction.setValid(false);
            }
        }
        
        // Validate Location
        if (correction.getLocation() == null || correction.getLocation().trim().isEmpty()) {
            String warning = "Demand correction (DemandId: " + correction.getDemandId() + 
                    ") missing Location";
            warnings.add(warning);
            correction.setValid(false);
        }
        
        return warnings;
    }
    
    /**
     * Send valid corrections to e-Commerce REST API (single attempt)
     */
    private boolean sendToECommerceAPI(List<DemandCorrection> corrections) {
        try {
            String jsonPayload = buildJsonPayload(corrections);
            
            URL url = new URL(ECOMMERCE_API_URL);
            HttpURLConnection connection = (HttpURLConnection) url.openConnection();
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setConnectTimeout(CONNECT_TIMEOUT);
            connection.setReadTimeout(READ_TIMEOUT);
            
            // Send request body
            try (OutputStream os = connection.getOutputStream()) {
                byte[] input = jsonPayload.getBytes("utf-8");
                os.write(input, 0, input.length);
            }
            
            // Check response code
            int responseCode = connection.getResponseCode();
            
            if (responseCode >= 200 && responseCode < 300) {
                LOGGER.info("e-Commerce API returned success code: " + responseCode);
                
                // Read response
                try (BufferedReader br = new BufferedReader(
                        new InputStreamReader(connection.getInputStream(), "utf-8"))) {
                    StringBuilder response = new StringBuilder();
                    String responseLine;
                    while ((responseLine = br.readLine()) != null) {
                        response.append(responseLine.trim());
                    }
                    LOGGER.info("e-Commerce API response: " + response.toString());
                }
                
                return true;
            } else {
                LOGGER.warning("e-Commerce API returned error code: " + responseCode);
                
                // Read error response
                try (BufferedReader br = new BufferedReader(
                        new InputStreamReader(connection.getErrorStream(), "utf-8"))) {
                    StringBuilder error = new StringBuilder();
                    String errorLine;
                    while ((errorLine = br.readLine()) != null) {
                        error.append(errorLine.trim());
                    }
                    LOGGER.warning("e-Commerce API error: " + error.toString());
                }
                
                return false;
            }
            
        } catch (Exception e) {
            LOGGER.log(Level.SEVERE, "Error connecting to e-Commerce API", e);
            return false;
        }
    }
    
    /**
     * Build JSON payload for e-Commerce API
     */
    private String buildJsonPayload(List<DemandCorrection> corrections) {
        StringBuilder json = new StringBuilder();
        json.append("{\"corrections\":[");
        
        for (int i = 0; i < corrections.size(); i++) {
            DemandCorrection correction = corrections.get(i);
            json.append("{");
            json.append("\"demandId\":\"").append(escapeJson(correction.getDemandId())).append("\",");
            json.append("\"itemId\":\"").append(escapeJson(correction.getItemId())).append("\",");
            json.append("\"quantity\":").append(correction.getQuantity()).append(",");
            json.append("\"correctionDate\":\"").append(escapeJson(correction.getCorrectionDate())).append("\",");
            json.append("\"location\":\"").append(escapeJson(correction.getLocation())).append("\",");
            json.append("\"reason\":\"").append(escapeJson(correction.getReason())).append("\"");
            json.append("}");
            
            if (i < corrections.size() - 1) {
                json.append(",");
            }
        }
        
        json.append("]}");
        return json.toString();
    }
    
    /**
     * Helper method to escape JSON special characters
     */
    private String escapeJson(String input) {
        if (input == null) return "";
        return input.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
    }
    
    /**
     * Helper method to get element value from XML
     */
    private String getElementValue(Element element, String tagName) {
        NodeList nodes = element.getElementsByTagName(tagName);
        if (nodes.getLength() > 0) {
            return nodes.item(0).getTextContent();
        }
        return null;
    }
    
    /**
     * Helper method to parse double value safely
     */
    private Double parseDouble(String value) {
        if (value == null || value.trim().isEmpty()) {
            return null;
        }
        try {
            return Double.parseDouble(value);
        } catch (NumberFormatException e) {
            LOGGER.warning("Invalid double value: " + value);
            return null;
        }
    }
    
    /**
     * Inner class representing a demand correction
     */
    private static class DemandCorrection {
        private String demandId;
        private String itemId;
        private Double quantity;
        private String correctionDate;
        private String location;
        private String reason;
        private boolean isValid = true;
        
        // Getters and Setters
        public String getDemandId() { return demandId; }
        public void setDemandId(String demandId) { this.demandId = demandId; }
        
        public String getItemId() { return itemId; }
        public void setItemId(String itemId) { this.itemId = itemId; }
        
        public Double getQuantity() { return quantity; }
        public void setQuantity(Double quantity) { this.quantity = quantity; }
        
        public String getCorrectionDate() { return correctionDate; }
        public void setCorrectionDate(String correctionDate) { this.correctionDate = correctionDate; }
        
        public String getLocation() { return location; }
        public void setLocation(String location) { this.location = location; }
        
        public String getReason() { return reason; }
        public void setReason(String reason) { this.reason = reason; }
        
        public boolean isValid() { return isValid; }
        public void setValid(boolean valid) { isValid = valid; }
    }
}