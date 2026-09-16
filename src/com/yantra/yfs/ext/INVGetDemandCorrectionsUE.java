package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.YIFApi;
import com.yantra.yfs.japi.xml.YXmlParser;
import com.yantra.yfs.core.event.YFSEnvironmentEvent;
import com.yantra.yfs.core.event.YFSEnvironmentEventListener;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

import javax.net.ssl.HttpsURLConnection;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Calendar;
import java.util.Date;
import java.util.Properties;

public class INVGetDemandCorrectionsUE {

    private static final String CONFIG_ENDPOINT_KEY = "rest.api.reservations.endpoint";
    private static final String CONFIG_JWT_KEY = "rest.api.jwt.token";
    private static final int DAYS_BACK = 7;
    private static final String DATE_FORMAT = "yyyy-MM-dd'T'HH:mm:ss'Z'";

    private YFSEnvironment env;
    private Properties config;

    public INVGetDemandCorrectionsUE(YFSEnvironment env) {
        this.env = env;
        this.config = loadConfiguration();
    }

    /**
     * Load configuration from Sterling properties file
     */
    private Properties loadConfiguration() {
        Properties props = new Properties();
        try {
            String configPath = System.getProperty("user.dir") + "/config/reservation-api.properties";
            java.io.FileInputStream fis = new java.io.FileInputStream(configPath);
            props.load(fis);
            fis.close();
        } catch (Exception e) {
            env.getLogger().warn("Configuration file not found, using defaults");
        }
        return props;
    }

    /**
     * Main method to get demand corrections for a store
     */
    public Document getDemandCorrections(String storeId) throws YFSException {
        try {
            // Validate input
            if (storeId == null || storeId.trim().isEmpty()) {
                throw new YFSException("Store ID cannot be null or empty");
            }

            // Fetch reservations from e-Commerce API
            String reservationsData = fetchReservationsFromAPI(storeId);

            // Transform reservations to demand corrections XML
            Document demandCorrectionsDoc = transformToDemandCorrections(reservationsData, storeId);

            env.getLogger().info("Successfully retrieved demand corrections for store: " + storeId);
            return demandCorrectionsDoc;

        } catch (Exception e) {
            env.getLogger().error("Error in getDemandCorrections: " + e.getMessage(), e);
            throw new YFSException(e.getMessage(), e);
        }
    }

    /**
     * Fetch reservations from e-Commerce REST API
     */
    private String fetchReservationsFromAPI(String storeId) throws Exception {
        String endpoint = config.getProperty(CONFIG_ENDPOINT_KEY);
        if (endpoint == null || endpoint.trim().isEmpty()) {
            throw new YFSException("REST API endpoint URL not configured");
        }

        String jwtToken = config.getProperty(CONFIG_JWT_KEY);
        if (jwtToken == null || jwtToken.trim().isEmpty()) {
            throw new YFSException("JWT token not configured");
        }

        // Calculate date range (last 7 days)
        String fromDate = getDateFromDaysBack(DAYS_BACK);
        String toDate = getCurrentDateString();

        // Build API URL with query parameters
        String apiUrl = endpoint + "?storeId=" + storeId + "&fromDate=" + fromDate + "&toDate=" + toDate;

        env.getLogger().info("Calling REST API: " + apiUrl);

        HttpsURLConnection connection = null;
        try {
            URL url = new URL(apiUrl);
            connection = (HttpsURLConnection) url.openConnection();
            connection.setRequestMethod("GET");
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("Authorization", "Bearer " + jwtToken);
            connection.setConnectTimeout(30000);
            connection.setReadTimeout(30000);

            int responseCode = connection.getResponseCode();
            if (responseCode != 200) {
                throw new YFSException("API call failed with status code: " + responseCode);
            }

            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(connection.getInputStream(), StandardCharsets.UTF_8));
            StringBuilder response = new StringBuilder();
            String line;
            while ((line = reader.readLine()) != null) {
                response.append(line);
            }
            reader.close();

            return response.toString();

        } finally {
            if (connection != null) {
                connection.disconnect();
            }
        }
    }

    /**
     * Transform API response to Sterling demand corrections XML format
     */
    private Document transformToDemandCorrections(String apiResponse, String storeId) throws Exception {
        Document doc = YXmlParser.createDocument("DemandCorrections");
        Element root = doc.getDocumentElement();

        try {
            // Parse JSON response (simple JSON parsing)
            org.json.JSONArray reservations = new org.json.JSONArray(apiResponse);

            for (int i = 0; i < reservations.length(); i++) {
                org.json.JSONObject reservation = reservations.getJSONObject(i);

                Element correctionElement = doc.createElement("DemandCorrection");
                correctionElement.setAttribute("StoreId", storeId);
                correctionElement.setAttribute("ReservationId", 
                    reservation.optString("reservationId", ""));
                correctionElement.setAttribute("Quantity", 
                    String.valueOf(reservation.optInt("quantity", 0)));
                correctionElement.setAttribute("SKU", 
                    reservation.optString("sku", ""));
                correctionElement.setAttribute("CreatedDate", 
                    reservation.optString("createdDate", ""));
                correctionElement.setAttribute("Status", 
                    reservation.optString("status", "ACTIVE"));

                Element itemElement = doc.createElement("Item");
                itemElement.setAttribute("ItemID", reservation.optString("sku", ""));
                itemElement.setAttribute("Quantity", String.valueOf(reservation.optInt("quantity", 0)));
                correctionElement.appendChild(itemElement);

                root.appendChild(correctionElement);
            }

        } catch (Exception e) {
            env.getLogger().error("Error transforming API response: " + e.getMessage(), e);
            throw new YFSException("Failed to transform API response: " + e.getMessage(), e);
        }

        return doc;
    }

    /**
     * Get date string from N days back
     */
    private String getDateFromDaysBack(int daysBack) {
        Calendar calendar = Calendar.getInstance();
        calendar.add(Calendar.DAY_OF_MONTH, -daysBack);
        return formatDate(calendar.getTime());
    }

    /**
     * Get current date string
     */
    private String getCurrentDateString() {
        return formatDate(new Date());
    }

    /**
     * Format date to ISO 8601 format
     */
    private String formatDate(Date date) {
        java.text.SimpleDateFormat sdf = new java.text.SimpleDateFormat(DATE_FORMAT);
        sdf.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
        return sdf.format(date);
    }

    /**
     * Validate JWT token expiry (optional enhanced security)
     */
    private boolean isJWTTokenValid(String token) {
        try {
            String[] parts = token.split("\\.");
            if (parts.length != 3) {
                return false;
            }
            String payload = new String(Base64.getDecoder().decode(parts[1]));
            org.json.JSONObject json = new org.json.JSONObject(payload);
            long expiryTime = json.getLong("exp") * 1000;
            return System.currentTimeMillis() < expiryTime;
        } catch (Exception e) {
            env.getLogger().warn("Could not validate JWT token: " + e.getMessage());
            return false;
        }
    }
}