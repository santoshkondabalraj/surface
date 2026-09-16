package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.xml.YFSXmlParser;
import com.yantra.yfs.japi.xml.YFSXmlParseException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;

public class INVGetDemandCorrectionsUE {

    private static final String JWT_TOKEN_PROPERTY = "ecommerce.jwt.token";
    private static final String API_ENDPOINT_PROPERTY = "ecommerce.reservations.api.endpoint";
    private static final String DEMAND_CORRECTION_ELEMENT = "DemandCorrection";
    private static final String RESERVATION_ELEMENT = "Reservation";
    private static final int CONNECTION_TIMEOUT = 30000;
    private static final int READ_TIMEOUT = 30000;

    /**
     * User Exit to fetch demand corrections from e-Commerce system based on reservations
     * from the last 7 days across all SKUs
     */
    public void getReservationsFromECommerce(YFSEnvironment env, Document inXML, Document outXML)
            throws YFSException {
        try {
            // Get JWT token and API endpoint from properties
            String jwtToken = env.getProperty(JWT_TOKEN_PROPERTY);
            String apiEndpoint = env.getProperty(API_ENDPOINT_PROPERTY);

            if (jwtToken == null || jwtToken.isEmpty()) {
                throw new YFSException("JWT token not configured in property: " + JWT_TOKEN_PROPERTY);
            }
            if (apiEndpoint == null || apiEndpoint.isEmpty()) {
                throw new YFSException("API endpoint not configured in property: " + API_ENDPOINT_PROPERTY);
            }

            // Calculate date range (last 7 days)
            String fromDate = getDateFromSevenDaysAgo();
            String toDate = getCurrentDate();

            // Build request payload
            String requestPayload = buildReservationRequestPayload(fromDate, toDate);

            // Fetch reservations from e-Commerce API
            String apiResponse = callECommerceReservationAPI(apiEndpoint, jwtToken, requestPayload);

            // Parse response and build demand corrections
            List<ReservationData> reservations = parseReservationResponse(apiResponse);

            // Build output XML with demand corrections
            buildDemandCorrectionOutput(outXML, reservations);

            env.getLogger().debug("Successfully fetched " + reservations.size() + 
                    " reservations from e-Commerce system");

        } catch (YFSException yfsEx) {
            env.getLogger().error("YFS Exception in INVGetDemandCorrectionsUE: " + yfsEx.getMessage(), yfsEx);
            throw yfsEx;
        } catch (Exception ex) {
            env.getLogger().error("Exception in INVGetDemandCorrectionsUE: " + ex.getMessage(), ex);
            throw new YFSException("Failed to fetch demand corrections: " + ex.getMessage(), ex);
        }
    }

    /**
     * Call e-Commerce REST API with JWT authentication to fetch reservations
     */
    private String callECommerceReservationAPI(String apiEndpoint, String jwtToken, String requestPayload)
            throws Exception {
        HttpURLConnection connection = null;
        try {
            URL url = new URL(apiEndpoint);
            connection = (HttpURLConnection) url.openConnection();
            
            // Set connection properties
            connection.setRequestMethod("POST");
            connection.setConnectTimeout(CONNECTION_TIMEOUT);
            connection.setReadTimeout(READ_TIMEOUT);
            
            // Set headers with JWT authentication
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("Authorization", "Bearer " + jwtToken);
            connection.setRequestProperty("Accept", "application/json");
            connection.setDoOutput(true);
            
            // Send request payload
            try (OutputStream os = connection.getOutputStream()) {
                byte[] input = requestPayload.getBytes(StandardCharsets.UTF_8);
                os.write(input, 0, input.length);
            }
            
            // Read response
            int responseCode = connection.getResponseCode();
            if (responseCode < 200 || responseCode >= 300) {
                String errorMessage = readErrorStream(connection);
                throw new Exception("API call failed with response code: " + responseCode + 
                        ". Error: " + errorMessage);
            }
            
            StringBuilder response = new StringBuilder();
            try (BufferedReader br = new BufferedReader(
                    new InputStreamReader(connection.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) {
                    response.append(line);
                }
            }
            
            return response.toString();
            
        } finally {
            if (connection != null) {
                connection.disconnect();
            }
        }
    }

    /**
     * Read error stream from failed API response
     */
    private String readErrorStream(HttpURLConnection connection) {
        try (BufferedReader br = new BufferedReader(
                new InputStreamReader(connection.getErrorStream(), StandardCharsets.UTF_8))) {
            StringBuilder errorResponse = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) {
                errorResponse.append(line);
            }
            return errorResponse.toString();
        } catch (Exception e) {
            return "Unable to read error stream: " + e.getMessage();
        }
    }

    /**
     * Build JSON request payload for reservation API call
     */
    private String buildReservationRequestPayload(String fromDate, String toDate) {
        StringBuilder payload = new StringBuilder();
        payload.append("{");
        payload.append("\"fromDate\":\"").append(fromDate).append("\",");
        payload.append("\"toDate\":\"").append(toDate).append("\",");
        payload.append("\"fetchAllSkus\":true,");
        payload.append("\"pageSize\":1000");
        payload.append("}");
        return payload.toString();
    }

    /**
     * Parse e-Commerce API JSON response and extract reservation data
     */
    private List<ReservationData> parseReservationResponse(String jsonResponse) throws Exception {
        List<ReservationData> reservations = new ArrayList<>();
        
        // Simple JSON parsing for standard e-Commerce response format
        // Expected format: {"reservations":[{"id":"...", "sku":"...", "quantity":N, "date":"..."}]}
        
        try {
            // Remove outer braces and get reservations array
            String reservationsArray = extractJsonArray(jsonResponse, "reservations");
            
            if (reservationsArray != null && !reservationsArray.isEmpty()) {
                String[] reservationObjects = splitJsonObjects(reservationsArray);
                
                for (String reservationObj : reservationObjects) {
                    ReservationData reservation = new ReservationData();
                    reservation.setId(extractJsonValue(reservationObj, "id"));
                    reservation.setSku(extractJsonValue(reservationObj, "sku"));
                    reservation.setQuantity(Integer.parseInt(
                            extractJsonValue(reservationObj, "quantity")));
                    reservation.setDate(extractJsonValue(reservationObj, "date"));
                    reservation.setCustomerId(extractJsonValue(reservationObj, "customerId"));
                    
                    reservations.add(reservation);
                }
            }
        } catch (Exception e) {
            throw new Exception("Failed to parse reservation response: " + e.getMessage(), e);
        }
        
        return reservations;
    }

    /**
     * Extract JSON array from response
     */
    private String extractJsonArray(String json, String arrayName) {
        String searchString = "\"" + arrayName + "\":[";
        int startIndex = json.indexOf(searchString);
        if (startIndex == -1) return null;
        
        startIndex += searchString.length();
        int bracketCount = 1;
        int endIndex = startIndex;
        
        while (endIndex < json.length() && bracketCount > 0) {
            char c = json.charAt(endIndex);
            if (c == '[') bracketCount++;
            else if (c == ']') bracketCount--;
            endIndex++;
        }
        
        return json.substring(startIndex, endIndex - 1);
    }

    /**
     * Split JSON objects from array
     */
    private String[] splitJsonObjects(String arrayContent) {
        List<String> objects = new ArrayList<>();
        int braceCount = 0;
        int startIndex = 0;
        
        for (int i = 0; i < arrayContent.length(); i++) {
            char c = arrayContent.charAt(i);
            if (c == '{') {
                if (braceCount == 0) startIndex = i;
                braceCount++;
            } else if (c == '}') {
                braceCount--;
                if (braceCount == 0) {
                    objects.add(arrayContent.substring(startIndex, i + 1));
                }
            }
        }
        
        return objects.toArray(new String[0]);
    }

    /**
     * Extract value from JSON object
     */
    private String extractJsonValue(String json, String key) {
        String searchString = "\"" + key + "\":";
        int startIndex = json.indexOf(searchString);
        if (startIndex == -1) return null;
        
        startIndex += searchString.length();
        while (startIndex < json.length() && 
               (json.charAt(startIndex) == ' ' || json.charAt(startIndex) == '\t')) {
            startIndex++;
        }
        
        if (startIndex >= json.length()) return null;
        
        char firstChar = json.charAt(startIndex);
        
        if (firstChar == '"') {
            // String value
            startIndex++;
            int endIndex = json.indexOf('"', startIndex);
            if (endIndex == -1) return null;
            return json.substring(startIndex, endIndex);
        } else if (firstChar == '{' || firstChar == '[') {
            // Object or array - return as is
            int braceCount = 1;
            int endIndex = startIndex + 1;
            char openChar = firstChar;
            char closeChar = (firstChar == '{') ? '}' : ']';
            
            while (endIndex < json.length() && braceCount > 0) {
                if (json.charAt(endIndex) == openChar) braceCount++;
                else if (json.charAt(endIndex) == closeChar) braceCount--;
                endIndex++;
            }
            return json.substring(startIndex, endIndex);
        } else {
            // Number or boolean
            int endIndex = startIndex;
            while (endIndex < json.length() && 
                   !Character.isWhitespace(json.charAt(endIndex)) &&
                   json.charAt(endIndex) != ',' &&
                   json.charAt(endIndex) != '}' &&
                   json.charAt(endIndex) != ']') {
                endIndex++;
            }
            return json.substring(startIndex, endIndex);
        }
    }

    /**
     * Build demand correction output XML
     */
    private void buildDemandCorrectionOutput(Document outXML, List<ReservationData> reservations) 
            throws YFSXmlParseException {
        Element rootElement = outXML.getDocumentElement();
        if (rootElement == null) {
            rootElement = outXML.createElement("DemandCorrections");
            outXML.appendChild(rootElement);
        }
        
        for (ReservationData reservation : reservations) {
            Element demandCorrectionElement = outXML.createElement(DEMAND_CORRECTION_ELEMENT);
            
            addElement(outXML, demandCorrectionElement, "ReservationId", reservation.getId());
            addElement(outXML, demandCorrectionElement, "SKU", reservation.getSku());
            addElement(outXML, demandCorrectionElement, "Quantity", 
                    String.valueOf(reservation.getQuantity()));
            addElement(outXML, demandCorrectionElement, "CustomerId", reservation.getCustomerId());
            addElement(outXML, demandCorrectionElement, "ReservationDate", reservation.getDate());
            addElement(outXML, demandCorrectionElement, "CorrectionType", "RESERVATION");
            
            rootElement.appendChild(demandCorrectionElement);
        }
    }

    /**
     * Add child element to parent element
     */
    private void addElement(Document doc, Element parent, String elementName, String value) {
        if (value != null && !value.isEmpty()) {
            Element element = doc.createElement(elementName);
            element.setTextContent(value);
            parent.appendChild(element);
        }
    }

    /**
     * Get current date in ISO format
     */
    private String getCurrentDate() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");
        return sdf.format(new Date());
    }

    /**
     * Get date from 7 days ago in ISO format
     */
    private String getDateFromSevenDaysAgo() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'");
        Date sevenDaysAgo = new Date(System.currentTimeMillis() - (7 * 24 * 60 * 60 * 1000));
        return sdf.format(sevenDaysAgo);
    }

    /**
     * Data class to hold reservation information
     */
    private static class ReservationData {
        private String id;
        private String sku;
        private int quantity;
        private String date;
        private String customerId;

        public String getId() {
            return id;
        }

        public void setId(String id) {
            this.id = id;
        }

        public String getSku() {
            return sku;
        }

        public void setSku(String sku) {
            this.sku = sku;
        }

        public int getQuantity() {
            return quantity;
        }

        public void setQuantity(int quantity) {
            this.quantity = quantity;
        }

        public String getDate() {
            return date;
        }

        public void setDate(String date) {
            this.date = date;
        }

        public String getCustomerId() {
            return customerId;
        }

        public void setCustomerId(String customerId) {
            this.customerId = customerId;
        }
    }
}