package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.xml.YXmlParser;
import com.yantra.yfs.japi.xml.YXmlParseException;
import com.yantra.yfs.core.inventory.InventoryUtils;
import com.yantra.yfs.core.inventory.InventoryAdjustmentVO;
import com.yantra.yfs.core.inventory.InventorySupplyVO;
import com.yantra.yfs.core.inventory.InventoryItemVO;
import com.yantra.yfs.core.inventory.InventoryNodeVO;
import com.yantra.yfs.core.inventory.datasync.InventoryDS;
import com.yantra.yfs.core.po.PurchaseOrderVO;
import com.yantra.yfs.core.po.PurchaseOrderLineVO;
import com.yantra.yfs.core.po.datasync.PurchaseOrderDS;
import com.yantra.yfs.core.inventory.InventoryAdjustmentLineVO;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import java.io.StringReader;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;

public class InTransitSupplyIngestUE {
    
    private static final String AURORA_WAREHOUSE_NODE_ID = "Aurora_WHI";
    private static final String SUPPLY_TYPE_INTRANSIT = "INTRANSIT";
    private static final SimpleDateFormat DATE_FORMAT = new SimpleDateFormat("yyyy-MM-dd");
    
    public void processInTransitSupplyIngestion(YFSEnvironment env, String inputXml) 
            throws YFSException {
        
        try {
            // Parse input XML containing PO line details
            Document inputDoc = parseXml(inputXml);
            Element rootElement = inputDoc.getDocumentElement();
            
            // Extract PO information from input
            String poNumber = rootElement.getAttribute("PONumber");
            String organizationCode = rootElement.getAttribute("OrganizationCode");
            
            NodeList poLinesList = rootElement.getElementsByTagName("POLine");
            
            List<InventoryAdjustmentVO> adjustments = new ArrayList<>();
            
            // Process each PO line
            for (int i = 0; i < poLinesList.getLength(); i++) {
                Element poLineElement = (Element) poLinesList.item(i);
                
                String itemID = poLineElement.getAttribute("ItemID");
                String skuNumber = poLineElement.getAttribute("SKU");
                String quantityStr = poLineElement.getAttribute("Quantity");
                String expectedArrivalDateStr = poLineElement.getAttribute("ExpectedArrivalDate");
                String uom = poLineElement.getAttribute("UOM");
                
                int quantity = Integer.parseInt(quantityStr);
                Date expectedArrivalDate = DATE_FORMAT.parse(expectedArrivalDateStr);
                
                // Create inventory adjustment for intransit supply
                InventoryAdjustmentVO adjustment = new InventoryAdjustmentVO();
                adjustment.setOrganizationCode(organizationCode);
                adjustment.setInventoryNodeId(AURORA_WAREHOUSE_NODE_ID);
                adjustment.setItemID(itemID);
                adjustment.setProductSKU(skuNumber);
                adjustment.setUnitOfMeasure(uom);
                adjustment.setAdjustmentType("SUPPLY");
                adjustment.setReference1(poNumber);
                adjustment.setReference2("INTRANSIT_FROM_PO");
                
                // Create supply line for intransit inventory
                InventoryAdjustmentLineVO supplyLine = new InventoryAdjustmentLineVO();
                supplyLine.setSupplyType(SUPPLY_TYPE_INTRANSIT);
                supplyLine.setQuantity(quantity);
                supplyLine.setExpectedArrivalDate(expectedArrivalDate);
                supplyLine.setStatus("INTRANSIT");
                supplyLine.setReference("PO_" + poNumber);
                
                adjustment.addAdjustmentLine(supplyLine);
                adjustments.add(adjustment);
            }
            
            // Apply all adjustments to inventory
            for (InventoryAdjustmentVO adjustment : adjustments) {
                applyInventoryAdjustment(env, adjustment);
            }
            
            env.log("Successfully ingested " + adjustments.size() + 
                   " intransit supply records from PO " + poNumber);
            
        } catch (Exception e) {
            throw new YFSException("Error processing intransit supply ingestion: " + e.getMessage(), e);
        }
    }
    
    private void applyInventoryAdjustment(YFSEnvironment env, InventoryAdjustmentVO adjustment) 
            throws YFSException {
        
        try {
            // Build adjustment XML
            String adjustmentXml = buildAdjustmentXml(adjustment);
            
            // Apply the adjustment using InventoryDS
            InventoryDS inventoryDS = new InventoryDS();
            inventoryDS.createAdjustment(env, adjustmentXml);
            
            env.log("Applied intransit supply adjustment for item: " + 
                   adjustment.getItemID() + " with expected arrival date: " + 
                   DATE_FORMAT.format(adjustment.getAdjustmentLines().get(0).getExpectedArrivalDate()));
            
        } catch (YFSException e) {
            throw new YFSException("Failed to apply inventory adjustment: " + e.getMessage(), e);
        }
    }
    
    private String buildAdjustmentXml(InventoryAdjustmentVO adjustment) {
        StringBuilder xml = new StringBuilder();
        
        xml.append("<?xml version=\"1.0\" encoding=\"UTF-8\"?>");
        xml.append("<InventoryAdjustment>");
        xml.append("<Header>");
        xml.append("<OrganizationCode>").append(escapeXml(adjustment.getOrganizationCode())).append("</OrganizationCode>");
        xml.append("<InventoryNodeId>").append(escapeXml(adjustment.getInventoryNodeId())).append("</InventoryNodeId>");
        xml.append("<AdjustmentType>").append(escapeXml(adjustment.getAdjustmentType())).append("</AdjustmentType>");
        xml.append("<Reference1>").append(escapeXml(adjustment.getReference1())).append("</Reference1>");
        xml.append("<Reference2>").append(escapeXml(adjustment.getReference2())).append("</Reference2>");
        xml.append("</Header>");
        xml.append("<Lines>");
        
        for (InventoryAdjustmentLineVO line : adjustment.getAdjustmentLines()) {
            xml.append("<Line>");
            xml.append("<ItemID>").append(escapeXml(adjustment.getItemID())).append("</ItemID>");
            xml.append("<ProductSKU>").append(escapeXml(adjustment.getProductSKU())).append("</ProductSKU>");
            xml.append("<UnitOfMeasure>").append(escapeXml(adjustment.getUnitOfMeasure())).append("</UnitOfMeasure>");
            xml.append("<SupplyType>").append(escapeXml(line.getSupplyType())).append("</SupplyType>");
            xml.append("<Quantity>").append(line.getQuantity()).append("</Quantity>");
            xml.append("<Status>").append(escapeXml(line.getStatus())).append("</Status>");
            xml.append("<ExpectedArrivalDate>").append(DATE_FORMAT.format(line.getExpectedArrivalDate())).append("</ExpectedArrivalDate>");
            xml.append("<Reference>").append(escapeXml(line.getReference())).append("</Reference>");
            xml.append("</Line>");
        }
        
        xml.append("</Lines>");
        xml.append("</InventoryAdjustment>");
        
        return xml.toString();
    }
    
    private Document parseXml(String xmlString) throws Exception {
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        DocumentBuilder builder = factory.newDocumentBuilder();
        return builder.parse(new StringReader(xmlString));
    }
    
    private String escapeXml(String text) {
        if (text == null) {
            return "";
        }
        return text.replace("&", "&amp;")
                   .replace("<", "&lt;")
                   .replace(">", "&gt;")
                   .replace("\"", "&quot;")
                   .replace("'", "&apos;");
    }
}