package com.yantra.yfs.japi.ue;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.ue.YFSUserExit;
import com.yantra.yfs.core.YFSObject;
import com.yantra.yfs.core.YFSXmlObject;
import com.yantra.yfs.japi.YFCObject;
import com.yantra.yfs.japi.ue.YFSUserExitException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.Transformer;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class INVGetSupplyCorrectionsUE implements YFSUserExit {

    private static final String SPS_COMMERCE_API_ENDPOINT = "https://api.spscommerce.com/v1/supply/corrections";
    private static final String SUPPLY_TYPE_INTRANSIT = "INTRANSIT";
    private static final int CONNECTION_TIMEOUT = 30000;
    private static final int READ_TIMEOUT = 30000;

    @Override
    public void validateInput(YFSEnvironment env, Document inXml) throws YFSUserExitException {
        // Input validation
        try {
            Element root = inXml.getDocumentElement();
            if (root == null) {
                throw new YFSUserExitException("Invalid input XML structure");
            }
        } catch (Exception e) {
            throw new YFSUserExitException("Input validation failed: " + e.getMessage());
        }
    }

    @Override
    public Document invoke(YFSEnvironment env, Document inXml) throws YFSUserExitException {
        try {
            // Parse input parameters
            Element inputRoot = inXml.getDocumentElement();
            String organizationCode = getElementValue(inputRoot, "OrganizationCode");
            String supplierId = getElementValue(inputRoot, "SupplierId");
            String warehouseId = getElementValue(inputRoot, "WarehouseId");

            // Invoke SPS Commerce API to fetch supply corrections
            String spsResponse = invokeSPSCommerceAPI(organizationCode, supplierId, warehouseId, env);

            // Parse SPS response and map shipped POs to INTRANSIT
            Document outputDoc = parseAndMapSPSResponse(spsResponse, env);

            return outputDoc;

        } catch (Exception e) {
            env.getSession().println("Error in INVGetSupplyCorrectionsUE: " + e.getMessage());
            e.printStackTrace();
            throw new YFSUserExitException("Failed to retrieve supply corrections: " + e.getMessage());
        }
    }

    /**
     * Invokes SPS Commerce API using Sterling's standard HTTP client utilities
     */
    private String invokeSPSCommerceAPI(String organizationCode, String supplierId, 
                                        String warehouseId, YFSEnvironment env) throws Exception {
        
        // Build API request URL with query parameters
        StringBuilder urlBuilder = new StringBuilder(SPS_COMMERCE_API_ENDPOINT);
        urlBuilder.append("?organizationCode=").append(URLEncoder.encode(organizationCode, StandardCharsets.UTF_8.toString()));
        urlBuilder.append("&supplierId=").append(URLEncoder.encode(supplierId, StandardCharsets.UTF_8.toString()));
        urlBuilder.append("&warehouseId=").append(URLEncoder.encode(warehouseId, StandardCharsets.UTF_8.toString()));

        URL url = new URL(urlBuilder.toString());
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();

        try {
            // Configure HTTP connection
            connection.setRequestMethod("GET");
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("Accept", "application/json");
            connection.setConnectTimeout(CONNECTION_TIMEOUT);
            connection.setReadTimeout(READ_TIMEOUT);

            // Add authentication headers if configured
            String authToken = getAuthenticationToken(env);
            if (authToken != null && !authToken.isEmpty()) {
                connection.setRequestProperty("Authorization", "Bearer " + authToken);
            }

            // Execute request
            int responseCode = connection.getResponseCode();
            if (responseCode != HttpURLConnection.HTTP_OK) {
                throw new Exception("SPS Commerce API returned status code: " + responseCode);
            }

            // Read response
            StringBuilder responseBuilder = new StringBuilder();
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(connection.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    responseBuilder.append(line);
                }
            }

            return responseBuilder.toString();

        } finally {
            connection.disconnect();
        }
    }

    /**
     * Parses SPS Commerce response and maps shipped POs to INTRANSIT supply type
     */
    private Document parseAndMapSPSResponse(String spsResponse, YFSEnvironment env) throws Exception {
        
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        factory.setFeature("http://xml.org/sax/features/external-general-entities", false);
        factory.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
        
        DocumentBuilder builder = factory.newDocumentBuilder();

        // Create output document
        Document outputDoc = builder.newDocument();
        Element supplyCorrectionsElement = outputDoc.createElement("SupplyCorrections");
        outputDoc.appendChild(supplyCorrectionsElement);

        // Parse JSON response (simplified - assume wrapped in XML by integration framework)
        try {
            Document spsDoc = builder.parse(new java.io.ByteArrayInputStream(spsResponse.getBytes(StandardCharsets.UTF_8)));
            Element spsRoot = spsDoc.getDocumentElement();
            
            NodeList purchaseOrders = spsRoot.getElementsByTagName("PurchaseOrder");
            
            for (int i = 0; i < purchaseOrders.getLength(); i++) {
                Element poElement = (Element) purchaseOrders.item(i);
                
                // Extract PO details
                String poNumber = getElementValue(poElement, "PONumber");
                String poStatus = getElementValue(poElement, "Status");
                String quantity = getElementValue(poElement, "Quantity");
                String receiptDate = getElementValue(poElement, "ReceiptDate");
                
                // Map shipped POs to INTRANSIT supply type
                if ("SHIPPED".equalsIgnoreCase(poStatus) || "IN_TRANSIT".equalsIgnoreCase(poStatus)) {
                    Element correctionElement = outputDoc.createElement("SupplyCorrection");
                    
                    addElement(outputDoc, correctionElement, "PONumber", poNumber);
                    addElement(outputDoc, correctionElement, "SupplyType", SUPPLY_TYPE_INTRANSIT);
                    addElement(outputDoc, correctionElement, "Quantity", quantity);
                    addElement(outputDoc, correctionElement, "ReceiptDate", receiptDate);
                    addElement(outputDoc, correctionElement, "OriginalStatus", poStatus);
                    
                    supplyCorrectionsElement.appendChild(correctionElement);
                }
            }
            
        } catch (Exception e) {
            env.getSession().println("Error parsing SPS response: " + e.getMessage());
            throw e;
        }

        return outputDoc;
    }

    /**
     * Retrieves authentication token from Sterling configuration
     */
    private String getAuthenticationToken(YFSEnvironment env) {
        try {
            // Placeholder for retrieving authentication token from Sterling configuration
            // In production, this would retrieve from secure configuration store
            String token = env.getSystemProperty("sps.commerce.auth.token");
            return token != null ? token : "";
        } catch (Exception e) {
            return null;
        }
    }

    /**
     * Utility method to extract element value from XML
     */
    private String getElementValue(Element parent, String elementName) {
        NodeList nodes = parent.getElementsByTagName(elementName);
        if (nodes.getLength() > 0) {
            return nodes.item(0).getTextContent();
        }
        return "";
    }

    /**
     * Utility method to add element to document
     */
    private void addElement(Document doc, Element parent, String tagName, String value) {
        Element element = doc.createElement(tagName);
        element.setTextContent(value != null ? value : "");
        parent.appendChild(element);
    }
}