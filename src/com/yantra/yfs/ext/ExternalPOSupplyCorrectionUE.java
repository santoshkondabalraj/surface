package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.xml.YXmlParser;
import com.yantra.yfs.japi.http.YFCHttpApi;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.Transformer;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import java.io.StringWriter;
import java.text.SimpleDateFormat;
import java.util.Date;

public class ExternalPOSupplyCorrectionUE {

    private static final String DEFAULT_SHIP_NODE = "Aurora_WH1";
    private static final String SUPPLY_TYPE_INTRANSIT = "INTRANSIT";
    
    /**
     * User Exit to fetch supply corrections from external PO system
     * and return them in Sterling's INVGetSupplyCorrectionsUE format
     */
    public void getSupplyCorrectionsFromExternalPO(
            YFSEnvironment env,
            Document inDoc) throws YFSException {
        
        try {
            // Parse input document to get item details
            Element rootElement = inDoc.getDocumentElement();
            String itemID = rootElement.getAttribute("ItemID");
            String uom = rootElement.getAttribute("UOM");
            String organizationCode = rootElement.getAttribute("OrganizationCode");
            
            // Call external PO system API to fetch pending POs
            Document externalPOData = fetchFromExternalPOSystem(itemID, organizationCode, env);
            
            // Transform external PO data to Sterling supply corrections format
            Document supplyCorrectionsDoc = transformToSupplyCorrections(
                    externalPOData, 
                    itemID, 
                    uom, 
                    organizationCode,
                    env);
            
            // Return the transformed document
            env.getResponse().setDocument(supplyCorrectionsDoc);
            
        } catch (Exception ex) {
            throw new YFSException("Error fetching supply corrections from external PO system: " + ex.getMessage(), ex);
        }
    }
    
    /**
     * Fetch PO data from external system
     * This method would call the external PO system API
     */
    private Document fetchFromExternalPOSystem(
            String itemID,
            String organizationCode,
            YFSEnvironment env) throws Exception {
        
        // In a real scenario, this would call an external REST/SOAP API
        // For now, we'll create a sample response structure
        // Expected format from external system:
        // <POList>
        //   <PO>
        //     <PONumber>PO-001</PONumber>
        //     <SKU>itemID</SKU>
        //     <Quantity>100</Quantity>
        //     <ExpectedArrivalDate>2024-02-15</ExpectedArrivalDate>
        //     <ShipNode>Aurora_WH2</ShipNode>
        //   </PO>
        // </POList>
        
        // Placeholder: Create document structure for demonstration
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        Document doc = factory.newDocumentBuilder().newDocument();
        
        // Call actual external system (would be implemented with HTTP client)
        // String externalResponse = callExternalPOAPI(itemID, organizationCode);
        // Parse response into doc
        
        return doc;
    }
    
    /**
     * Transform external PO data to Sterling INVGetSupplyCorrectionsUE format
     */
    private Document transformToSupplyCorrections(
            Document externalPOData,
            String itemID,
            String uom,
            String organizationCode,
            YFSEnvironment env) throws Exception {
        
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        Document supplyCorrDoc = factory.newDocumentBuilder().newDocument();
        
        // Root element: SupplyCorrections
        Element rootElement = supplyCorrDoc.createElement("SupplyCorrections");
        rootElement.setAttribute("ItemID", itemID);
        rootElement.setAttribute("OrganizationCode", organizationCode);
        supplyCorrDoc.appendChild(rootElement);
        
        // Get PO list from external data
        NodeList poNodes = externalPOData.getElementsByTagName("PO");
        
        for (int i = 0; i < poNodes.getLength(); i++) {
            Element poElement = (Element) poNodes.item(i);
            
            // Extract PO details
            String sku = getElementValue(poElement, "SKU");
            String quantity = getElementValue(poElement, "Quantity");
            String expectedArrivalDate = getElementValue(poElement, "ExpectedArrivalDate");
            String shipNode = getElementValue(poElement, "ShipNode");
            String poNumber = getElementValue(poElement, "PONumber");
            
            // Validate SKU matches
            if (!sku.equals(itemID)) {
                continue;
            }
            
            // Map ship node - use default if not provided
            if (shipNode == null || shipNode.trim().isEmpty()) {
                shipNode = DEFAULT_SHIP_NODE;
            }
            
            // Create SupplyCorrection element for each PO
            Element correctionElement = supplyCorrDoc.createElement("SupplyCorrection");
            
            // Add supply detail with INTRANSIT type
            Element supplyElement = supplyCorrDoc.createElement("Supply");
            supplyElement.setAttribute("SupplyType", SUPPLY_TYPE_INTRANSIT);
            supplyElement.setAttribute("ShipNode", shipNode);
            supplyElement.setAttribute("Quantity", quantity);
            supplyElement.setAttribute("ReceiptDate", expectedArrivalDate);
            supplyElement.setAttribute("Reference", poNumber);
            supplyElement.setAttribute("UOM", uom);
            
            correctionElement.appendChild(supplyElement);
            rootElement.appendChild(correctionElement);
        }
        
        return supplyCorrDoc;
    }
    
    /**
     * Helper method to extract element value from XML
     */
    private String getElementValue(Element parent, String tagName) {
        NodeList nodes = parent.getElementsByTagName(tagName);
        if (nodes.getLength() > 0) {
            return nodes.item(0).getTextContent();
        }
        return null;
    }
    
    /**
     * Utility method to convert Document to String for logging/debugging
     */
    private String documentToString(Document doc) throws Exception {
        TransformerFactory tf = TransformerFactory.newInstance();
        Transformer transformer = tf.newTransformer();
        StringWriter writer = new StringWriter();
        transformer.transform(new DOMSource(doc), new StreamResult(writer));
        return writer.getBuffer().toString();
    }
}