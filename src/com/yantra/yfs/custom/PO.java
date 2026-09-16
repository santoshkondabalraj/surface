```java
package com.yantra.yfs.custom;

import com.yantra.yfs.japi.YFSException;
import com.yantra.yfs.japi.ue.INVGetSupplyCorrectionsUE;
import com.yantra.yfs.japi.YFSEnvironment;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

public class PO SystemSupplyCorrectionsUE implements INVGetSupplyCorrectionsUE {

    @Override
    public void correctSupplyDetails(
        YFSEnvironment env,
        Document inXML,
        Document outXML) throws YFSException {
        
        try {
            Element inRoot = inXML.getDocumentElement();
            
            // 1. Extract the item/shipnode from input
            String itemID = inRoot.getAttribute("ItemID");
            String organizationCode = inRoot.getAttribute("OrganizationCode");
            String shipNode = inRoot.getAttribute("ShipNode");
            
            // 2. Query your external PO system
            POSystemConnector poSystem = new POSystemConnector(env);
            POData poData = poSystem.fetchPOData(itemID, shipNode);
            
            if (poData != null && !poData.isEmpty()) {
                // 3. Create supply elements for each PO
                Element suppliesElement = outXML.getDocumentElement();
                
                for (PO po : poData.getPOs()) {
                    Element supplyElement = outXML.createElement("Supply");
                    supplyElement.setAttribute("SupplyType", "INTRANSIT");
                    supplyElement.setAttribute("SupplyReferenceType", "INBOUND");
                    supplyElement.setAttribute("SupplyReference", po.getPoNumber());
                    supplyElement.setAttribute("Quantity", po.getQuantity().toString());
                    supplyElement.setAttribute("ETA", po.getExpectedArrivalDate());
                    supplyElement.setAttribute("ItemID", itemID);
                    supplyElement.setAttribute("ShipNode", shipNode);
                    
                    suppliesElement.appendChild(supplyElement);
                }
            }
            
        } catch (Exception e) {
            throw new YFSException("Error in PO System Supply Corrections", e);
        }
    }
}
```