package com.sterling.inventory.ue;

import com.yantra.yfc.dom.YFCDocument;
import com.yantra.yfc.dom.YFCElement;
import com.yantra.yfc.log.YFCLogCategory;
import com.sterling.inventory.ecommerce.EcommerceApiClient;
import com.sterling.inventory.demand.DemandTransformer;
import com.sterling.inventory.demand.DemandCorrection;
import com.sterling.inventory.exception.DemandCorrectionException;

public class INVGetDemandCorrectionsUE {

    private static final YFCLogCategory logger = 
        YFCLogCategory.instance(INVGetDemandCorrectionsUE.class);

    private EcommerceApiClient apiClient;
    private DemandTransformer demandTransformer;

    public INVGetDemandCorrectionsUE() {
        this.apiClient = new EcommerceApiClient();
        this.demandTransformer = new DemandTransformer();
    }

    /**
     * Main entry point called by Sterling
     * Orchestrates: API call → Transform → Populate output
     */
    public void getDemandCorrectionsUE(YFCDocument inputXML, YFCDocument outputXML) 
            throws Exception {
        
        long startTime = System.currentTimeMillis();
        logger.beginTimer("INVGetDemandCorrectionsUE");
        
        try {
            YFCElement inputElement = inputXML.getDocumentElement();
            String shipNode = inputElement.getAttribute("ShipNode");
            String organizationCode = inputElement.getAttribute("OrganizationCode");
            String enterpriseCode = inputElement.getAttribute("EnterpriseCode", "DEFAULT");
            
            logger.info("=== INVGetDemandCorrectionsUE START ===");
            logger.info("ShipNode: " + shipNode);
            logger.info("OrganizationCode: " + organizationCode);
            
            // Step 1: Fetch from e-Commerce API
            logger.info("Fetching reservations from e-Commerce API...");
            java.util.List<DemandCorrection> demandCorrections = 
                apiClient.fetchReservations(shipNode, organizationCode);
            
            logger.info("Received " + demandCorrections.size() + " demand corrections");
            
            // Step 2: Transform to Sterling XML
            logger.info("Transforming to Sterling Demand XML format...");
            demandTransformer.populateOutputXML(outputXML, demandCorrections, 
                shipNode, organizationCode);
            
            logger.info("=== INVGetDemandCorrectionsUE SUCCESS ===");
            
        } catch (DemandCorrectionException e) {
            logger.error("Business logic error: " + e.getMessage(), e);
            demandTransformer.populateErrorXML(outputXML, e);
            throw e;
        } catch (Exception e) {
            logger.error("INVGetDemandCorrectionsUE FAILED: " + e.getMessage(), e);
            demandTransformer.populateErrorXML(outputXML, e);
            throw e;
        } finally {
            logger.endTimer();
            long elapsedMs = System.currentTimeMillis() - startTime;
            logger.info("Execution time: " + elapsedMs + "ms");
        }
    }
}