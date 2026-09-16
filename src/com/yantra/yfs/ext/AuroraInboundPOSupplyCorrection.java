package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.YFSObject;
import com.yantra.yfs.japi.ajax.WSCIS;
import com.yantra.yfs.japi.ajax.WSCISException;
import com.yantra.yfs.japi.ajax.WSDom;
import com.yantra.yfs.japi.ajax.WSException;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import java.util.ArrayList;
import java.util.List;
import java.util.HashMap;
import java.util.Map;

public class AuroraInboundPOSupplyCorrection {
    
    private YFSEnvironment env;
    private static final String AURORA_WAREHOUSE = "Aurora";
    private static final String SUPPLY_TYPE = "INTRANSIT";
    
    public AuroraInboundPOSupplyCorrection(YFSEnvironment environment) {
        this.env = environment;
    }
    
    /**
     * Main entry point to process all inbound POs to Aurora warehouse
     * and create Intransit supply records in Sterling
     */
    public void processAuroraInboundPOs() throws YFSException {
        try {
            // Step 1: Fetch all inbound POs for Aurora warehouse from external system
            List<Map<String, String>> externalPOs = fetchExternalInboundPOs();
            
            if (externalPOs == null || externalPOs.isEmpty()) {
                env.getLoggerInstance().info("No inbound POs found for Aurora warehouse");
                return;
            }
            
            env.getLoggerInstance().info("Found " + externalPOs.size() + " inbound POs for Aurora warehouse");
            
            // Step 2: For each external PO, create Intransit supply in Sterling
            for (Map<String, String> externalPO : externalPOs) {
                try {
                    createIntransitSupply(externalPO);
                } catch (YFSException e) {
                    env.getLoggerInstance().error("Error processing PO: " + externalPO.get("poNumber") + 
                        " - " + e.getMessage());
                    // Continue processing other POs on error
                }
            }
            
        } catch (Exception e) {
            env.getLoggerInstance().error("Error in AuroraInboundPOSupplyCorrection: " + e.getMessage());
            throw new YFSException(e);
        }
    }
    
    /**
     * Fetch all inbound POs for Aurora warehouse from external system
     */
    private List<Map<String, String>> fetchExternalInboundPOs() throws YFSException {
        List<Map<String, String>> poList = new ArrayList<>();
        
        try {
            // Query Sterling for all inbound POs destined for Aurora warehouse
            Document inboundDoc = env.createDocument("PurchaseOrders");
            Element poFilter = inboundDoc.getDocumentElement();
            poFilter.setAttribute("ReceivingNode", AURORA_WAREHOUSE);
            poFilter.setAttribute("OrderType", "PO");
            
            // Search for POs with PENDING or RELEASED status (inbound)
            Element statusElement = inboundDoc.createElement("PurchaseOrderStatus");
            statusElement.setAttribute("Status", "PENDING");
            poFilter.appendChild(statusElement);
            
            // Get list of inbound POs
            Document resultDoc = WSCIS.invokeSCProcedure(env, "getPurchaseOrders", inboundDoc);
            
            if (resultDoc != null) {
                NodeList poNodes = resultDoc.getElementsByTagName("PurchaseOrder");
                
                for (int i = 0; i < poNodes.getLength(); i++) {
                    Element poElement = (Element) poNodes.item(i);
                    
                    Map<String, String> poData = new HashMap<>();
                    poData.put("poNumber", poElement.getAttribute("OrderNumber"));
                    poData.put("poKey", poElement.getAttribute("OrderKey"));
                    poData.put("supplierID", poElement.getAttribute("VendorID"));
                    poData.put("receivingNode", poElement.getAttribute("ReceivingNode"));
                    poData.put("creationDate", poElement.getAttribute("CreationDate"));
                    
                    // Extract line items
                    NodeList lineNodes = poElement.getElementsByTagName("PurchaseOrderLine");
                    List<Map<String, String>> lineItems = new ArrayList<>();
                    
                    for (int j = 0; j < lineNodes.getLength(); j++) {
                        Element lineElement = (Element) lineNodes.item(j);
                        Map<String, String> lineData = new HashMap<>();
                        lineData.put("itemID", lineElement.getAttribute("ItemID"));
                        lineData.put("quantity", lineElement.getAttribute("OrderedQty"));
                        lineData.put("uom", lineElement.getAttribute("UnitOfMeasure"));
                        lineData.put("lineNumber", lineElement.getAttribute("LineNumber"));
                        lineItems.add(lineData);
                    }
                    
                    poData.put("lineItemCount", String.valueOf(lineNodes.getLength()));
                    poList.add(poData);
                }
            }
            
        } catch (WSException e) {
            env.getLoggerInstance().error("Error fetching inbound POs from Sterling: " + e.getMessage());
            throw new YFSException(e);
        }
        
        return poList;
    }
    
    /**
     * Create Intransit supply record in Sterling for external PO
     */
    private void createIntransitSupply(Map<String, String> externalPO) throws YFSException {
        try {
            String poNumber = externalPO.get("poNumber");
            String poKey = externalPO.get("poKey");
            String receivingNode = externalPO.get("receivingNode");
            
            // Fetch full PO details from Sterling
            Document poDetailsDoc = env.createDocument("PurchaseOrder");
            Element poElement = poDetailsDoc.getDocumentElement();
            poElement.setAttribute("OrderKey", poKey);
            
            Document fullPODoc = WSCIS.invokeSCProcedure(env, "getPurchaseOrderDetails", poDetailsDoc);
            
            if (fullPODoc == null) {
                env.getLoggerInstance().warn("Could not fetch details for PO: " + poNumber);
                return;
            }
            
            // Create Intransit supply document for each line item
            NodeList lineNodes = fullPODoc.getElementsByTagName("PurchaseOrderLine");
            
            for (int i = 0; i < lineNodes.getLength(); i++) {
                Element lineElement = (Element) lineNodes.item(i);
                
                String itemID = lineElement.getAttribute("ItemID");
                String quantity = lineElement.getAttribute("OrderedQty");
                String uom = lineElement.getAttribute("UnitOfMeasure");
                
                // Create inventory supply record
                Document invSupplyDoc = env.createDocument("InventorySupply");
                Element supplyElement = invSupplyDoc.getDocumentElement();
                
                supplyElement.setAttribute("Node", receivingNode);
                supplyElement.setAttribute("ItemID", itemID);
                supplyElement.setAttribute("Quantity", quantity);
                supplyElement.setAttribute("UOM", uom);
                supplyElement.setAttribute("SupplyType", SUPPLY_TYPE);
                supplyElement.setAttribute("Tag", poNumber);
                supplyElement.setAttribute("ShipmentKey", "");
                
                // Add supply details
                Element detailElement = invSupplyDoc.createElement("SupplyDetail");
                detailElement.setAttribute("SupplyQty", quantity);
                detailElement.setAttribute("UOM", uom);
                detailElement.setAttribute("ReceiptID", "");
                detailElement.setAttribute("ReceiptLineID", "");
                supplyElement.appendChild(detailElement);
                
                // Create the supply record in Sterling
                try {
                    WSCIS.invokeSCProcedure(env, "createInventorySupply", invSupplyDoc);
                    env.getLoggerInstance().info("Created Intransit supply for PO: " + poNumber + 
                        ", Item: " + itemID + ", Quantity: " + quantity);
                } catch (WSException e) {
                    env.getLoggerInstance().error("Error creating Intransit supply for PO: " + poNumber + 
                        ", Item: " + itemID + " - " + e.getMessage());
                    throw new YFSException(e);
                }
            }
            
        } catch (WSException e) {
            env.getLoggerInstance().error("Error in createIntransitSupply: " + e.getMessage());
            throw new YFSException(e);
        }
    }
    
    /**
     * Utility method to validate Intransit supply creation
     */
    public boolean validateIntransitSupply(String nodeID, String itemID, String poNumber) 
            throws YFSException {
        try {
            Document queryDoc = env.createDocument("InventorySupply");
            Element element = queryDoc.getDocumentElement();
            element.setAttribute("Node", nodeID);
            element.setAttribute("ItemID", itemID);
            element.setAttribute("SupplyType", SUPPLY_TYPE);
            element.setAttribute("Tag", poNumber);
            
            Document resultDoc = WSCIS.invokeSCProcedure(env, "getInventorySupply", queryDoc);
            
            if (resultDoc != null) {
                NodeList nodes = resultDoc.getElementsByTagName("InventorySupply");
                return nodes.getLength() > 0;
            }
            
            return false;
            
        } catch (WSException e) {
            env.getLoggerInstance().error("Error validating Intransit supply: " + e.getMessage());
            throw new YFSException(e);
        }
    }
}