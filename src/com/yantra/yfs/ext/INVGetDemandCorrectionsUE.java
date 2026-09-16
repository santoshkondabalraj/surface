package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.xml.XmlApi;
import com.yantra.yfs.japi.YCPBase;
import com.yantra.yfs.core.inventory.demand.YDPGetDemandCorrectionsUE;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.Transformer;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import java.io.File;
import java.io.StringWriter;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLConnection;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Scanner;
import java.util.HashMap;
import java.util.Map;

public class INVGetDemandCorrectionsUE implements YDPGetDemandCorrectionsUE {
    
    private static final String ENV_ENDPOINT_KEY = "ECOMMERCE_RESERVATIONS_ENDPOINT";
    private static final String ENV_SCHEMA_PATH_KEY = "DEMAND_SCHEMA_PATH";
    private static final String DAYS_LOOKBACK = "7";
    
    @Override
    public void preProcess(YFSEnvironment env, Document inXml) throws YFSException {
        // Not used in this implementation
    }
    
    @Override
    public void postProcess(YFSEnvironment env, Document inXml) throws YFSException {
        // Not used in this implementation
    }
    
    @Override
    public Document intercept(YFSEnvironment env, Document inXml) throws YFSException {
        try {
            env.getLog("INVGetDemandCorrectionsUE").debug("Starting demand data interception and transformation");
            
            // Step 1: Retrieve configuration from .env file
            String ecommerceEndpoint = getEnvironmentVariable(ENV_ENDPOINT_KEY);
            String schemaPath = getEnvironmentVariable(ENV_SCHEMA_PATH_KEY);
            
            if (ecommerceEndpoint == null || ecommerceEndpoint.isEmpty()) {
                throw new YFSException("Missing configuration: " + ENV_ENDPOINT_KEY);
            }
            if (schemaPath == null || schemaPath.isEmpty()) {
                throw new YFSException("Missing configuration: " + ENV_SCHEMA_PATH_KEY);
            }
            
            env.getLog("INVGetDemandCorrectionsUE").debug("Endpoint: " + ecommerceEndpoint);
            env.getLog("INVGetDemandCorrectionsUE").debug("Schema Path: " + schemaPath);
            
            // Step 2: Fetch reservations from e-Commerce REST API (last 7 days)
            String reservationsData = fetchReservationsFromAPI(ecommerceEndpoint, DAYS_LOOKBACK);
            env.getLog("INVGetDemandCorrectionsUE").debug("Retrieved reservations data from API");
            
            // Step 3: Parse reservations response
            Document reservationsDoc = parseXmlString(reservationsData);
            
            // Step 4: Load schema for validation
            Document schemaDoc = loadSchema(schemaPath);
            
            // Step 5: Transform demand data during initial retrieval phase
            Document transformedDemand = transformDemandData(inXml, reservationsDoc, schemaDoc, env);
            
            env.getLog("INVGetDemandCorrectionsUE").debug("Demand data transformation completed successfully");
            
            return transformedDemand;
            
        } catch (Exception e) {
            env.getLog("INVGetDemandCorrectionsUE").error("Error in demand interception: " + e.getMessage(), e);
            throw new YFSException(e.getMessage(), e);
        }
    }
    
    /**
     * Fetches reservations from e-Commerce API for the specified number of days
     */
    private String fetchReservationsFromAPI(String endpoint, String daysLookback) throws Exception {
        URL url = new URL(endpoint);
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setRequestMethod("GET");
        conn.setRequestProperty("Accept", "application/xml");
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(15000);
        
        // Add query parameter for lookback period
        if (!endpoint.contains("?")) {
            url = new URL(endpoint + "?days=" + daysLookback);
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("GET");
            conn.setRequestProperty("Accept", "application/xml");
        }
        
        int responseCode = conn.getResponseCode();
        if (responseCode != HttpURLConnection.HTTP_OK) {
            throw new Exception("API returned status code: " + responseCode);
        }
        
        Scanner scanner = new Scanner(conn.getInputStream()).useDelimiter("\\A");
        String result = scanner.hasNext() ? scanner.next() : "";
        scanner.close();
        conn.disconnect();
        
        return result;
    }
    
    /**
     * Parses an XML string into a Document
     */
    private Document parseXmlString(String xmlString) throws Exception {
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setNamespaceAware(true);
        DocumentBuilder builder = factory.newDocumentBuilder();
        
        // Parse from string
        org.xml.sax.InputSource is = new org.xml.sax.InputSource(new java.io.StringReader(xmlString));
        return builder.parse(is);
    }
    
    /**
     * Loads schema from file path on the server
     */
    private Document loadSchema(String schemaPath) throws Exception {
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setNamespaceAware(true);
        DocumentBuilder builder = factory.newDocumentBuilder();
        
        File schemaFile = new File(schemaPath);
        if (!schemaFile.exists()) {
            throw new Exception("Schema file not found at: " + schemaPath);
        }
        
        return builder.parse(schemaFile);
    }
    
    /**
     * Transforms demand data by intercepting during initial retrieval phase
     * Merges reservation data from e-Commerce API with demand data
     */
    private Document transformDemandData(Document demandDoc, Document reservationsDoc, 
                                        Document schemaDoc, YFSEnvironment env) throws Exception {
        
        // Create a new document for transformed demand
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setNamespaceAware(true);
        DocumentBuilder builder = factory.newDocumentBuilder();
        Document transformedDoc = builder.newDocument();
        
        // Clone the root element from original demand
        Element originalRoot = demandDoc.getDocumentElement();
        Element newRoot = (Element) transformedDoc.importNode(originalRoot.cloneNode(true), true);
        transformedDoc.appendChild(newRoot);
        
        // Extract reservation data from API response
        Map<String, Integer> reservationMap = extractReservationCorrections(reservationsDoc);
        
        env.getLog("INVGetDemandCorrectionsUE").debug("Extracted " + reservationMap.size() + " reservation records");
        
        // Apply corrections to demand data
        NodeList demandItems = newRoot.getElementsByTagName("DemandLine");
        for (int i = 0; i < demandItems.getLength(); i++) {
            Element demandLine = (Element) demandItems.item(i);
            String itemId = demandLine.getAttribute("ItemID");
            
            if (reservationMap.containsKey(itemId)) {
                Integer correctedQuantity = reservationMap.get(itemId);
                demandLine.setAttribute("CorrectedQuantity", correctedQuantity.toString());
                demandLine.setAttribute("CorrectionSource", "ECOMMERCE_RESERVATIONS");
                demandLine.setAttribute("CorrectionTimestamp", LocalDateTime.now().toString());
                
                env.getLog("INVGetDemandCorrectionsUE").debug(
                    "Applied correction for ItemID: " + itemId + ", Quantity: " + correctedQuantity);
            }
        }
        
        return transformedDoc;
    }
    
    /**
     * Extracts reservation corrections from API response document
     * Creates a map of ItemID to corrected quantity
     */
    private Map<String, Integer> extractReservationCorrections(Document reservationsDoc) throws Exception {
        Map<String, Integer> correctionMap = new HashMap<>();
        
        // Parse reservation records from API response
        NodeList reservations = reservationsDoc.getElementsByTagName("Reservation");
        
        for (int i = 0; i < reservations.getLength(); i++) {
            Element reservation = (Element) reservations.item(i);
            
            String itemId = reservation.getAttribute("ItemID");
            String quantityStr = reservation.getAttribute("Quantity");
            
            if (itemId != null && !itemId.isEmpty() && quantityStr != null && !quantityStr.isEmpty()) {
                try {
                    Integer quantity = Integer.parseInt(quantityStr);
                    
                    // Aggregate quantities if multiple reservations for same item
                    if (correctionMap.containsKey(itemId)) {
                        correctionMap.put(itemId, correctionMap.get(itemId) + quantity);
                    } else {
                        correctionMap.put(itemId, quantity);
                    }
                } catch (NumberFormatException e) {
                    // Skip invalid quantity values
                    continue;
                }
            }
        }
        
        return correctionMap;
    }
    
    /**
     * Retrieves environment variable from system properties or .env
     */
    private String getEnvironmentVariable(String key) {
        // First try system environment variables
        String value = System.getenv(key);
        
        // Then try system properties
        if (value == null || value.isEmpty()) {
            value = System.getProperty(key);
        }
        
        return value;
    }
    
    /**
     * Converts Document to XML String for logging/debugging
     */
    private String documentToString(Document doc) throws Exception {
        TransformerFactory tf = TransformerFactory.newInstance();
        Transformer transformer = tf.newTransformer();
        StringWriter writer = new StringWriter();
        transformer.transform(new DOMSource(doc), new StreamResult(writer));
        return writer.getBuffer().toString();
    }
}