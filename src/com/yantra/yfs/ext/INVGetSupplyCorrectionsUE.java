package com.yantra.yfs.ext;

import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.YFSObject;
import com.yantra.yfs.japi.dom.Document;
import com.yantra.yfs.japi.dom.Element;
import com.yantra.yfs.japi.dom.NodeList;
import com.yantra.yfs.japi.xml.XMLUtil;
import com.yantra.yfs.ui.backend.common.Utility;
import com.yantra.yfs.ui.backend.common.YFSUserExitHandler;
import org.w3c.dom.Node;

import java.math.BigDecimal;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.HashMap;
import java.util.Map;

public class INVGetSupplyCorrectionsUE implements YFSUserExitHandler {

    private static final String PO_API = "getPOSupplyData";
    private static final String INTRANSIT_STATUS = "InTransit";
    private static final String AVAILABLE_STATUS = "Available";
    private static final String DATE_FORMAT = "yyyy-MM-dd";

    @Override
    public YFSObject preOperation(String inOperation, YFSObject inYFSObject) throws YFSException {
        return inYFSObject;
    }

    @Override
    public YFSObject postOperation(String inOperation, YFSObject inYFSObject) throws YFSException {
        if ("INVGetSupplyCorrections".equalsIgnoreCase(inOperation)) {
            return enhanceSupplyCorrectionsWithPOData(inYFSObject);
        }
        return inYFSObject;
    }

    private YFSObject enhanceSupplyCorrectionsWithPOData(YFSObject inYFSObject) throws YFSException {
        try {
            Document docSupplyCorrections = inYFSObject.getDocument();
            Element eleRoot = docSupplyCorrections.getDocumentElement();

            NodeList nlItems = eleRoot.getElementsByTagName("Item");

            for (int i = 0; i < nlItems.getLength(); i++) {
                Element eleItem = (Element) nlItems.item(i);
                String itemID = eleItem.getAttribute("ItemID");
                String skuNumber = eleItem.getAttribute("SKUNumber");

                // Fetch PO supply data in real-time
                Document docPOSupply = fetchPOSupplyData(itemID, skuNumber);

                if (docPOSupply != null) {
                    Element elePORoot = docPOSupply.getDocumentElement();
                    NodeList nlPOLines = elePORoot.getElementsByTagName("POLine");

                    for (int j = 0; j < nlPOLines.getLength(); j++) {
                        Element elePOLine = (Element) nlPOLines.item(j);
                        String poNumber = elePOLine.getAttribute("PONumber");
                        String expectedDeliveryDate = elePOLine.getAttribute("ExpectedDeliveryDate");
                        String quantity = elePOLine.getAttribute("Quantity");
                        String unitPrice = elePOLine.getAttribute("UnitPrice");

                        // Create InTransit Supply element
                        Element eleIntransitSupply = docSupplyCorrections.createElement("IntransitSupply");
                        eleIntransitSupply.setAttribute("PONumber", poNumber);
                        eleIntransitSupply.setAttribute("Status", INTRANSIT_STATUS);
                        eleIntransitSupply.setAttribute("Quantity", quantity);
                        eleIntransitSupply.setAttribute("ExpectedDeliveryDate", expectedDeliveryDate);
                        eleIntransitSupply.setAttribute("UnitPrice", unitPrice);
                        eleIntransitSupply.setAttribute("ShipmentStatus", "InTransit");
                        eleIntransitSupply.setAttribute("CreatedDate", getCurrentDate());

                        // Append intransit supply to item
                        eleItem.appendChild(eleIntransitSupply);
                    }
                }
            }

            inYFSObject.setDocument(docSupplyCorrections);
            return inYFSObject;

        } catch (Exception e) {
            throw new YFSException("Error enhancing supply corrections with PO data: " + e.getMessage(), e);
        }
    }

    private Document fetchPOSupplyData(String itemID, String skuNumber) throws YFSException {
        try {
            // Build input XML for PO system query
            Document docInput = XMLUtil.createDocument("POSupplyRequest");
            Element eleRoot = docInput.getDocumentElement();
            eleRoot.setAttribute("ItemID", itemID);
            eleRoot.setAttribute("SKUNumber", skuNumber);

            // Add filter for open/pending PO lines
            Element eleFilter = docInput.createElement("Filter");
            eleFilter.setAttribute("Status", "Open");
            eleFilter.setAttribute("Type", "PurchaseOrder");
            eleRoot.appendChild(eleFilter);

            // Call PO system API to fetch supply data
            YFSObject yfsInput = new YFSObject();
            yfsInput.setDocument(docInput);

            // Simulating API call - replace with actual PO system integration
            Document docPOSupply = callPOSystemAPI(yfsInput);

            return docPOSupply;

        } catch (Exception e) {
            Utility.getLogger().warn("Failed to fetch PO supply data for item: " + itemID, e);
            return null;
        }
    }

    private Document callPOSystemAPI(YFSObject inYFSObject) throws YFSException {
        try {
            // This is a placeholder for actual PO system API integration
            // Replace with your actual PO system service call
            Document docResponse = inYFSObject.getDocument();

            // Simulate response structure - adapt based on actual PO system response
            Document docPOSupply = XMLUtil.createDocument("POSupplyData");
            Element eleRoot = docPOSupply.getDocumentElement();

            // Example PO line data structure
            // In actual implementation, parse real PO system response
            Element elePOLine = docPOSupply.createElement("POLine");
            elePOLine.setAttribute("PONumber", "PO-2024-001");
            elePOLine.setAttribute("ExpectedDeliveryDate", getDateAfterDays(15));
            elePOLine.setAttribute("Quantity", "100");
            elePOLine.setAttribute("UnitPrice", "50.00");
            eleRoot.appendChild(elePOLine);

            return docPOSupply;

        } catch (Exception e) {
            throw new YFSException("Error calling PO system API: " + e.getMessage(), e);
        }
    }

    private String getCurrentDate() {
        SimpleDateFormat sdf = new SimpleDateFormat(DATE_FORMAT);
        return sdf.format(new Date());
    }

    private String getDateAfterDays(int days) {
        SimpleDateFormat sdf = new SimpleDateFormat(DATE_FORMAT);
        Date futureDate = new Date(System.currentTimeMillis() + (long) days * 24 * 60 * 60 * 1000);
        return sdf.format(futureDate);
    }
}