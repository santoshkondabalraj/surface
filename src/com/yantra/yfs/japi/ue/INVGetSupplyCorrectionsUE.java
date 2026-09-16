package com.yantra.yfs.japi.ue;

import com.yantra.base.YFCObject;
import com.yantra.interop.comm.DataExchange;
import com.yantra.yfs.japi.YFSEnvironment;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import java.net.HttpURLConnection;
import java.net.URL;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

/**
 * INVGetSupplyCorrectionsUE: Enriches ATP availability by fetching INTRANSIT supply
 * from external PO system and injecting it into getATP response.
 * 
 * Business Logic:
 * - Called during getATP API execution
 * - Fetches open POs for an item at a given warehouse from external system
 * - Adds INTRANSIT supplies to response with ETA from PO system
 * - Maintains reference to PO number for traceability
 */
public class INVGetSupplyCorrectionsUE implements com.yantra.yfs.japi.ue.INVGetSupplyCorrectionsUE {

    /**
     * invoke: Called by getATP to enrich supply list
     * 
     * Input XML structure:
     * <Inventory>
     *   <Item ItemID="SKU123"/>
     *   <ShipNode Node="Aurora_Warehouse_Internal"/>
     *   <SupplyList>
     *     <!-- Existing supplies from Sterling inventory -->
     *   </SupplyList>
     * </Inventory>
     */
    public void invoke(YFSEnvironment env, Document inXML) throws Exception {
        
        try {
            // Step 1: Extract context from input XML
            Element inventory = inXML.getDocumentElement();
            Element itemElement = (Element) inventory.getElementsByTagName("Item").item(0);
            Element shipNodeElement = (Element) inventory.getElementsByTagName("ShipNode").item(0);
            
            String itemID = itemElement.getAttribute("ItemID");
            String shipNode = shipNodeElement.getAttribute("Node");
            
            env.getLogger().logDebug("INVGetSupplyCorrectionsUE: Processing " +
                                     "ItemID=" + itemID + " at ShipNode=" + shipNode);
            
            // Step 2: Call external PO system for inbound supplies
            POSupply[] poSupplies = fetchInboundPOSupply(itemID, shipNode, env);
            
            if (poSupplies == null || poSupplies.length == 0) {
                env.getLogger().logDebug("No inbound PO supplies found for " + itemID);
                return;
            }
            
            // Step 3: Add INTRANSIT supplies to SupplyList
            Element supplyListElement = (Element) inventory.getElementsByTagName("SupplyList").item(0);
            
            for (POSupply poSupply : poSupplies) {
                Element supplyElement = inXML.createElement("Supply");
                
                // Required attributes for INTRANSIT supply
                supplyElement.setAttribute("SupplyType", "INTRANSIT");
                supplyElement.setAttribute("Quantity", String.valueOf(poSupply.quantity));
                supplyElement.setAttribute("ETA", poSupply.expectedArrivalDate);
                
                // Reference attributes for traceability
                supplyElement.setAttribute("SupplyReferenceType", "PO");
                supplyElement.setAttribute("SupplyReference", poSupply.poNumber);
                supplyElement.setAttribute("SupplyLineReference", poSupply.poLineNumber);
                
                supplyListElement.appendChild(supplyElement);
                
                env.getLogger().logDebug("Added INTRANSIT supply: PO=" + poSupply.poNumber +
                                        " Qty=" + poSupply.quantity + " ETA=" + poSupply.expectedArrivalDate);
            }
            
            env.getLogger().logDebug("Successfully added " + poSupplies.length + " INTRANSIT supplies");
            
        } catch (Exception e) {
            // CRITICAL: Don't throw exception - getATP must complete even if UE fails
            // Log error but allow ATP to proceed with Sterling inventory only
            env.getLogger().logError("ERROR in INVGetSupplyCorrectionsUE: " + e.getMessage(), e);
            // Gracefully degrade - return original supplies from Sterling
        }
    }
    
    /**
     * fetchInboundPOSupply: Call external PO system via HTTP REST API
     * 
     * Expected external API behavior:
     * - Request: GET /po-api/supplies?sku={itemID}&warehouse={shipNode}
     * - Response: JSON array of open inbound POs
     * - Each PO object: {po_number, po_line, sku, qty, eta}
     */
    private POSupply[] fetchInboundPOSupply(String itemID, String shipNode, YFSEnvironment env) {
        try {
            String externalPOURL = buildPOSystemURL(itemID, shipNode);
            env.getLogger().logDebug("Calling external PO system: " + externalPOURL);
            
            // TODO: Externalize these connection parameters
            HttpURLConnection conn = (HttpURLConnection) new URL(externalPOURL).openConnection();
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(5000);  // 5 second timeout
            conn.setReadTimeout(5000);
            
            int responseCode = conn.getResponseCode();
            if (responseCode != 200) {
                env.getLogger().logError("PO system returned HTTP " + responseCode);
                return null;
            }
            
            // Parse JSON response
            BufferedReader reader = new BufferedReader(new InputStreamReader(conn.getInputStream()));
            StringBuilder response = new StringBuilder();
            String line;
            while ((line = reader.readLine()) != null) {
                response.append(line);
            }
            reader.close();
            
            JsonArray poArray = JsonParser.parseString(response.toString()).getAsJsonArray();
            POSupply[] supplies = new POSupply[poArray.size()];
            
            for (int i = 0; i < poArray.size(); i++) {
                JsonObject poJson = poArray.get(i).getAsJsonObject();
                supplies[i] = new POSupply(
                    poJson.get("po_number").getAsString(),
                    poJson.get("po_line").getAsString(),
                    poJson.get("qty").getAsLong(),
                    poJson.get("eta").getAsString()  // Expected format: "YYYY-MM-DD"
                );
            }
            
            return supplies;
            
        } catch (Exception e) {
            env.getLogger().logError("Failed to fetch external PO supplies: " + e.getMessage(), e);
            return null;  // Fail gracefully - return null, not exception
        }
    }
    
    private String buildPOSystemURL(String itemID, String shipNode) {
        // TODO: Externalize this configuration
        // Example: String baseURL = getConfigProperty("po.system.base.url");
        String baseURL = "http://po-system-prod.example.com/api";
        return baseURL + "/supplies?sku=" + itemID + "&warehouse=" + shipNode;
    }
    
    /**
     * Simple data holder for PO supply information
     */
    private static class POSupply {
        String poNumber;
        String poLineNumber;
        long quantity;
        String expectedArrivalDate;
        
        POSupply(String poNumber, String poLineNumber, long quantity, String expectedArrivalDate) {
            this.poNumber = poNumber;
            this.poLineNumber = poLineNumber;
            this.quantity = quantity;
            this.expectedArrivalDate = expectedArrivalDate;
        }
    }
}