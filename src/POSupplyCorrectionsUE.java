public class POSupplyCorrectionsUE implements INVGetSupplyCorrectionsUE {
    
    // Step 1: Call external PO REST API
    public void getSupplyCorrections(YFSEnvironment env, Document inXML, Document outXML) 
        throws Exception {
        
        Element rootIn = inXML.getDocumentElement();
        
        // Extract parameters from Sterling's call
        String shipNode = rootIn.getAttribute("ShipNode");      // Aurora
        String itemID = rootIn.getAttribute("ItemID");          // SKU from Sterling
        String enterpriseCode = rootIn.getAttribute("EnterpriseCode");
        
        // Step 2: Call your external PO System REST API
        try {
            List<POLine> inboundPOs = fetchPOsFromExternalSystem(shipNode, itemID);
            
            // Step 3: Transform PO data → Sterling supply corrections XML
            for (POLine po : inboundPOs) {
                addSupplyCorrection(
                    outXML,
                    po.getSKU(),
                    po.getQuantity(),
                    po.getExpectedArrivalDate(),  // → ETA field
                    "INTRANSIT",                   // SUPPLY_TYPE
                    po.getPONumber(),              // SUPPLY_REFERENCE
                    shipNode,
                    enterpriseCode
                );
            }
            
        } catch (Exception e) {
            // Error handling (see circuit breaker section below)
            handlePOSystemError(env, e);
        }
    }
    
    private List<POLine> fetchPOsFromExternalSystem(String warehouse, String itemID) {
        // REST call to your PO system
        // Example: GET http://po-system.company.com/api/inbound-po?warehouse=Aurora&sku=itemID
    }
}