private List<POLine> fetchPOsFromExternalSystem(String warehouse, String itemID) 
    throws Exception {
    
    List<POLine> inboundPOs = new ArrayList<>();
    HttpClient httpClient = null;
    
    try {
        // Initialize HTTP client with connection pooling & timeouts
        httpClient = HttpClientBuilder.create()
            .setMaxConnTotal(50)
            .setMaxConnPerRoute(20)
            .setConnectionManagerShared(true)
            .build();
        
        // 1. BUILD REST QUERY to PO System
        String poSystemUrl = ConfigurationManager.getInstance()
            .getProperty("PO_SYSTEM_BASE_URL"); // e.g., http://po-system.company.com/api
        
        String requestUrl = String.format(
            "%s/inbound-po?warehouse=%s&sku=%s&status=OPEN",
            poSystemUrl,
            URLEncoder.encode(warehouse, "UTF-8"),
            URLEncoder.encode(itemID, "UTF-8")
        );
        
        HttpGet httpGet = new HttpGet(requestUrl);
        httpGet.setHeader("Authorization", "Bearer " + getAuthToken());
        httpGet.setHeader("Accept", "application/json");
        httpGet.setConnectTimeout(new Integer(5000)); // 5s timeout
        httpGet.setSocketTimeout(new Integer(10000)); // 10s timeout
        
        // 2. EXECUTE REST CALL with error handling
        HttpResponse response = httpClient.execute(httpGet);
        int statusCode = response.getStatusLine().getStatusCode();
        
        if (statusCode == 200) {
            // 3. PARSE JSON RESPONSE
            String responseBody = EntityUtils.toString(
                response.getEntity(), StandardCharsets.UTF_8
            );
            JSONArray poArray = new JSONArray(responseBody);
            
            // 4. TRANSFORM to POLine objects
            for (int i = 0; i < poArray.length(); i++) {
                JSONObject poLine = poArray.getJSONObject(i);
                
                POLine line = new POLine();
                line.setSKU(poLine.getString("item_sku"));
                line.setQuantity(
                    new BigDecimal(poLine.getDouble("ordered_qty"))
                );
                line.setExpectedArrivalDate(
                    parseDate(poLine.getString("expected_arrival_date"))
                );
                line.setPONumber(poLine.getString("po_number"));
                line.setLineNumber(poLine.getInt("line_number"));
                line.setSupplier(poLine.getString("supplier_code")); // Optional
                
                inboundPOs.add(line);
            }
        } 
        else if (statusCode == 404) {
            // NO INBOUND POs for this SKU - expected behavior
            YFCLoggerUtil.info(
                this.getClass(),
                "No inbound POs found for SKU: " + itemID + 
                " at warehouse: " + warehouse
            );
        } 
        else if (statusCode == 401 || statusCode == 403) {
            // Auth error - refresh token and retry (once)
            refreshAuthToken();
            return fetchPOsFromExternalSystem(warehouse, itemID);
        } 
        else {
            // Server error - propagate
            throw new Exception(
                "PO System returned error " + statusCode + ": " +
                response.getStatusLine().getReasonPhrase()
            );
        }
        
    } 
    catch (ConnectTimeoutException | SocketTimeoutException e) {
        // Network timeout - circuit breaker logs this
        YFCLoggerUtil.error(
            this.getClass(),
            "Timeout connecting to PO System for warehouse=" + 
            warehouse + ", sku=" + itemID,
            e
        );
        // Fallback: return empty list (no supply corrections applied)
        return new ArrayList<>();
    } 
    catch (IOException e) {
        YFCLoggerUtil.error(
            this.getClass(),
            "IO Error communicating with PO System",
            e
        );
        throw new Exception("PO System integration failure", e);
    } 
    finally {
        if (httpClient != null) {
            try {
                httpClient.getConnectionManager().shutdown();
            } catch (Exception e) {
                // Ignore
            }
        }
    }
    
    return inboundPOs;
}