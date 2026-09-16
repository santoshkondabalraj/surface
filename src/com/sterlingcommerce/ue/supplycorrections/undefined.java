package com.sterlingcommerce.ue.supplycorrections;

import com.sterlingcommerce.baseutil.BaseUtil;
import com.sterlingcommerce.oms.domain.Supply;
import com.sterlingcommerce.oms.domain.SupplyDao;
import com.sterlingcommerce.oms.iapi.OMSException;
import com.sterlingcommerce.oms.iapi.OMSObject;
import com.sterlingcommerce.oms.iapi.UserExitException;
import com.sterlingcommerce.oms.iapi.ues.UserExit;
import com.sterlingcommerce.oms.iapi.ues.UserExitPhase;
import com.sterlingcommerce.oms.iapi.ues.UserExitRequest;
import com.sterlingcommerce.oms.iapi.ues.UserExitResponse;
import com.sterlingcommerce.oms.logic.ues.UEInput;
import com.sterlingcommerce.oms.logic.ues.UEOutput;
import java.util.Date;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/**
 * Supply Corrections User Exit
 * 
 * Purpose: Creates new Supply records for in-transit supply with corrected quantities and dates
 * Input: XML document containing supply correction data from external PO system
 * Output: New Supply records with populated ARRIVALDATE
 */
public class SupplyCorrectionUE extends UserExit {

    private static final String LOG_PREFIX = "[SupplyCorrectionUE]";
    private SupplyDao supplyDao;

    @Override
    public UserExitResponse executeUserExit(UserExitRequest request)
            throws UserExitException, OMSException {

        UserExitResponse response = new UserExitResponse();

        try {
            // Phase check
            if (!UserExitPhase.PHASE_POST.equals(request.getPhase())) {
                response.setReturnStatus(UserExitResponse.RETURN_STATUS_SUCCESS);
                return response;
            }

            // Extract input document
            UEInput input = request.getUEInput();
            Document inputDoc = input.getInputXML();

            if (inputDoc == null) {
                BaseUtil.logVerbose(
                    LOG_PREFIX + " No input XML document provided"
                );
                response.setReturnStatus(UserExitResponse.RETURN_STATUS_SUCCESS);
                return response;
            }

            // Parse supply corrections from input
            NodeList supplyNodes = inputDoc.getElementsByTagName("Supply");
            
            if (supplyNodes == null || supplyNodes.getLength() == 0) {
                BaseUtil.logVerbose(
                    LOG_PREFIX + " No supply correction records found in input"
                );
                response.setReturnStatus(UserExitResponse.RETURN_STATUS_SUCCESS);
                return response;
            }

            // Initialize DAO
            initializeSupplyDao(request);

            // Process each supply correction
            for (int i = 0; i < supplyNodes.getLength(); i++) {
                Element supplyElement = (Element) supplyNodes.item(i);
                processSupplyCorrection(supplyElement, request);
            }

            // Build output response
            Document outputDoc = buildOutputDocument(inputDoc);
            UEOutput output = new UEOutput();
            output.setOutputXML(outputDoc);
            request.setUEOutput(output);

            BaseUtil.logVerbose(
                LOG_PREFIX + " Successfully processed " + supplyNodes.getLength()
                    + " supply corrections"
            );
            response.setReturnStatus(UserExitResponse.RETURN_STATUS_SUCCESS);

        } catch (Exception e) {
            BaseUtil.logException(
                LOG_PREFIX + " Error processing supply corrections", e
            );
            response.setReturnStatus(UserExitResponse.RETURN_STATUS_ERROR);
            response.setErrorDescription(e.getMessage());
            throw new UserExitException(e.getMessage(), e);
        }

        return response;
    }

    /**
     * Process individual supply correction and create new Supply record
     */
    private void processSupplyCorrection(Element supplyElement, UserExitRequest request)
            throws OMSException {

        try {
            // Extract correction data from XML
            String itemId = getElementTextContent(supplyElement, "ItemID");
            String node = getElementTextContent(supplyElement, "Node");
            String quantity = getElementTextContent(supplyElement, "Quantity");
            String supplyType = getElementTextContent(supplyElement, "SupplyType");
            String arrivalDateStr = getElementTextContent(supplyElement, "ArrivalDate");
            String orderId = getElementTextContent(supplyElement, "OrderID");

            // Validation
            if (BaseUtil.isVoid(itemId) || BaseUtil.isVoid(node)
                    || BaseUtil.isVoid(quantity)) {
                BaseUtil.logWarning(
                    LOG_PREFIX + " Skipping supply correction: missing required fields"
                );
                return;
            }

            // Parse quantity
            double qty = Double.parseDouble(quantity);
            if (qty <= 0) {
                BaseUtil.logWarning(
                    LOG_PREFIX + " Skipping supply correction: invalid quantity " + qty
                );
                return;
            }

            // Parse arrival date
            Date arrivalDate = null;
            if (!BaseUtil.isVoid(arrivalDateStr)) {
                arrivalDate = parseDate(arrivalDateStr);
            }

            // Create new Supply record
            Supply newSupply = new Supply();
            newSupply.setItemID(itemId);
            newSupply.setNode(node);
            newSupply.setSupplyType(
                !BaseUtil.isVoid(supplyType) ? supplyType : "INTRANSIT"
            );
            newSupply.setQuantity(qty);

            // Set ARRIVALDATE if provided
            if (arrivalDate != null) {
                newSupply.setArrivalDate(arrivalDate);
            }

            // Set optional order reference
            if (!BaseUtil.isVoid(orderId)) {
                newSupply.setOrderID(orderId);
            }

            // Set additional defaults
            newSupply.setReceiptStatus("EXPECTED");
            newSupply.setLastModificationProgramID("SupplyCorrectionUE");
            newSupply.setLastModificationTimestamp(new Date());

            // Persist the new supply record
            supplyDao.createSupply(newSupply);

            BaseUtil.logVerbose(
                LOG_PREFIX + " Created new Supply record: ItemID=" + itemId
                    + ", Node=" + node + ", Quantity=" + qty
                    + ", SupplyType=" + newSupply.getSupplyType()
                    + (arrivalDate != null ? ", ArrivalDate=" + arrivalDate : "")
            );

        } catch (NumberFormatException e) {
            BaseUtil.logException(
                LOG_PREFIX + " Invalid quantity format in supply correction", e
            );
            throw new OMSException("Invalid quantity format: " + e.getMessage());
        } catch (Exception e) {
            BaseUtil.logException(
                LOG_PREFIX + " Error processing individual supply correction", e
            );
            throw new OMSException(
                "Error processing supply correction: " + e.getMessage(), e
            );
        }
    }

    /**
     * Initialize Supply Data Access Object
     */
    private void initializeSupplyDao(UserExitRequest request) throws OMSException {
        if (supplyDao == null) {
            OMSObject omsObject = request.getOMSObject();
            supplyDao = new SupplyDao(omsObject);
        }
    }

    /**
     * Helper method to extract text content from XML element
     */
    private String getElementTextContent(Element parent, String tagName) {
        NodeList elements = parent.getElementsByTagName(tagName);
        if (elements != null && elements.getLength() > 0) {
            String content = elements.item(0).getTextContent();
            return (content != null) ? content.trim() : null;
        }
        return null;
    }

    /**
     * Parse date string (supports ISO 8601 format: yyyy-MM-dd or yyyy-MM-dd'T'HH:mm:ss)
     */
    private Date parseDate(String dateStr) throws Exception {
        if (BaseUtil.isVoid(dateStr)) {
            return null;
        }

        try {
            // Handle ISO 8601 format
            if (dateStr.contains("T")) {
                return javax.xml.bind.DatatypeConverter.parseDateTime(dateStr).getTime();
            } else {
                // Handle simple date format
                java.text.SimpleDateFormat sdf = new java.text.SimpleDateFormat(
                    "yyyy-MM-dd"
                );
                return sdf.parse(dateStr);
            }
        } catch (Exception e) {
            BaseUtil.logWarning(
                LOG_PREFIX + " Could not parse date: " + dateStr + ". Error: "
                    + e.getMessage()
            );
            return null;
        }
    }

    /**
     * Build output XML document with processing results
     */
    private Document buildOutputDocument(Document inputDoc) throws Exception {
        Document outputDoc = javax.xml.parsers.DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .newDocument();

        Element rootElement = outputDoc.createElement("SupplyCorrectionResponse");
        rootElement.setAttribute("status", "SUCCESS");
        rootElement.setAttribute("timestamp", new Date().toString());
        outputDoc.appendChild(rootElement);

        Element messageElement = outputDoc.createElement("Message");
        messageElement.setTextContent("Supply corrections processed successfully");
        rootElement.appendChild(messageElement);

        return outputDoc;
    }

}