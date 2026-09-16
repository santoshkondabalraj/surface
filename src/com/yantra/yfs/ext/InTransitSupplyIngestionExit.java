package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSEnvironment;
import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.YFSObject;
import com.yantra.yfs.japi.xml.XMLUtil;
import com.yantra.yfs.japi.YFSUserExit;
import com.yantra.yfs.japi.http.YFSHTTPServer;
import com.yantra.framework.logging.Logger;
import com.yantra.framework.logging.LoggerFactory;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import javax.xml.parsers.DocumentBuilder;
import javax.xml.parsers.DocumentBuilderFactory;
import java.io.StringReader;
import java.util.Date;
import java.text.SimpleDateFormat;

public class InTransitSupplyIngestionExit implements YFSUserExit {
    
    private static final Logger logger = LoggerFactory.getLogger(InTransitSupplyIngestionExit.class);
    private static final String SUPPLY_TYPE_INTRANSIT = "INTRANSIT";
    private static final String API_CREATE_SUPPLY = "createSupply";
    
    @Override
    public void setProperties() {
        // Additional properties can be set here if needed
    }
    
    @Override
    public Document invoke(YFSEnvironment env, Document inputDoc) throws YFSException {
        try {
            logger.info("InTransitSupplyIngestionExit: Processing in-transit supply ingestion");
            
            Element rootElement = inputDoc.getDocumentElement();
            
            // Extract PO details from input
            String poNumber = XMLUtil.getString(rootElement, "PONumber");
            String itemId = XMLUtil.getString(rootElement, "ItemID");
            String quantity = XMLUtil.getString(rootElement, "Quantity");
            String etaDate = XMLUtil.getString(rootElement, "ETA");
            String nodeId = XMLUtil.getString(rootElement, "NodeID");
            String uom = XMLUtil.getString(rootElement, "UOM");
            
            logger.debug("Processing PO: " + poNumber + ", ItemID: " + itemId + 
                        ", Quantity: " + quantity + ", ETA: " + etaDate + ", NodeID: " + nodeId);
            
            // Validate mandatory fields
            if (isEmpty(poNumber) || isEmpty(itemId) || isEmpty(quantity) || 
                isEmpty(etaDate) || isEmpty(nodeId)) {
                throw new YFSException("Missing mandatory fields: PONumber, ItemID, Quantity, ETA, NodeID");
            }
            
            // Parse and validate ETA date
            Date parsedETA = parseDate(etaDate);
            if (parsedETA == null) {
                throw new YFSException("Invalid ETA date format: " + etaDate + ". Expected format: yyyy-MM-dd or yyyy-MM-dd HH:mm:ss");
            }
            
            // Validate quantity is numeric
            double qty;
            try {
                qty = Double.parseDouble(quantity);
                if (qty <= 0) {
                    throw new YFSException("Quantity must be greater than zero");
                }
            } catch (NumberFormatException e) {
                throw new YFSException("Invalid quantity format: " + quantity);
            }
            
            // Build createSupply input XML
            Document createSupplyDoc = buildCreateSupplyDocument(
                poNumber, itemId, quantity, etaDate, nodeId, uom, parsedETA, env
            );
            
            // Invoke createSupply API
            YFSObject createSupplyObj = env.getApi().invoke(API_CREATE_SUPPLY, createSupplyDoc);
            Document resultDoc = createSupplyObj.getDocument();
            
            logger.info("Successfully created in-transit supply record for PO: " + poNumber + 
                       ", ItemID: " + itemId);
            
            // Build response document
            Document responseDoc = buildResponseDocument(resultDoc, env);
            
            return responseDoc;
            
        } catch (YFSException yfsEx) {
            logger.error("YFSException in InTransitSupplyIngestionExit: " + yfsEx.getMessage(), yfsEx);
            throw yfsEx;
        } catch (Exception ex) {
            logger.error("Exception in InTransitSupplyIngestionExit: " + ex.getMessage(), ex);
            throw new YFSException(ex.getMessage(), ex);
        }
    }
    
    private Document buildCreateSupplyDocument(String poNumber, String itemId, String quantity,
            String etaDate, String nodeId, String uom, Date parsedETA, YFSEnvironment env) 
            throws Exception {
        
        DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
        DocumentBuilder db = dbf.newDocumentBuilder();
        Document doc = db.newDocument();
        
        Element rootElement = doc.createElement("Supply");
        doc.appendChild(rootElement);
        
        // Set supply type as INTRANSIT
        rootElement.setAttribute("SupplyType", SUPPLY_TYPE_INTRANSIT);
        rootElement.setAttribute("ItemID", itemId);
        rootElement.setAttribute("NodeID", nodeId);
        rootElement.setAttribute("Quantity", quantity);
        
        if (!isEmpty(uom)) {
            rootElement.setAttribute("UOM", uom);
        }
        
        // Add ETA date
        String formattedETA = formatDate(parsedETA, "yyyy-MM-dd HH:mm:ss");
        rootElement.setAttribute("ETA", formattedETA);
        
        // Add PO reference as custom field/attribute
        Element referenceElement = doc.createElement("References");
        referenceElement.setAttribute("ReferenceType", "PO");
        referenceElement.setAttribute("ReferenceName", poNumber);
        rootElement.appendChild(referenceElement);
        
        // Add supply detail for ATP consideration with future promise
        Element supplyDetailElement = doc.createElement("SupplyDetails");
        supplyDetailElement.setAttribute("IsInTransit", "Y");
        supplyDetailElement.setAttribute("ETADate", formattedETA);
        rootElement.appendChild(supplyDetailElement);
        
        return doc;
    }
    
    private Document buildResponseDocument(Document resultDoc, YFSEnvironment env) 
            throws Exception {
        
        DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
        DocumentBuilder db = dbf.newDocumentBuilder();
        Document responseDoc = db.newDocument();
        
        Element responseRoot = responseDoc.createElement("InTransitSupplyResponse");
        responseDoc.appendChild(responseRoot);
        
        Element statusElement = responseDoc.createElement("Status");
        statusElement.setTextContent("SUCCESS");
        responseRoot.appendChild(statusElement);
        
        Element messageElement = responseDoc.createElement("Message");
        messageElement.setTextContent("In-transit supply record created successfully");
        responseRoot.appendChild(messageElement);
        
        // Copy relevant details from result
        Element resultRoot = resultDoc.getDocumentElement();
        if (resultRoot != null) {
            String supplyId = resultRoot.getAttribute("SupplyID");
            if (!isEmpty(supplyId)) {
                Element supplyIdElement = responseDoc.createElement("SupplyID");
                supplyIdElement.setTextContent(supplyId);
                responseRoot.appendChild(supplyIdElement);
            }
        }
        
        return responseDoc;
    }
    
    private Date parseDate(String dateStr) {
        String[] formats = {
            "yyyy-MM-dd HH:mm:ss",
            "yyyy-MM-dd",
            "yyyy-MM-dd'T'HH:mm:ss",
            "yyyy-MM-dd'T'HH:mm:ss.SSS"
        };
        
        for (String format : formats) {
            try {
                SimpleDateFormat sdf = new SimpleDateFormat(format);
                sdf.setLenient(false);
                return sdf.parse(dateStr);
            } catch (Exception e) {
                // Try next format
            }
        }
        return null;
    }
    
    private String formatDate(Date date, String format) {
        try {
            SimpleDateFormat sdf = new SimpleDateFormat(format);
            return sdf.format(date);
        } catch (Exception e) {
            logger.error("Error formatting date: " + e.getMessage());
            return date.toString();
        }
    }
    
    private boolean isEmpty(String value) {
        return value == null || value.trim().isEmpty();
    }
}