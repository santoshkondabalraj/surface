"""Sterling OMS Interop HTTP Servlet tool."""
import os
import httpx
import logging

logger = logging.getLogger(__name__)

_INTEROP_URL = os.getenv("OMS_INTEROP_URL", "http://localhost:7001/smcfs/interop/InteropHttpServlet")
_PROG_ID = os.getenv("OMS_PROG_ID", "SterlingHttpTester")
_USER = os.getenv("OMS_USER", "admin")
_PASSWORD = os.getenv("OMS_PASSWORD", "password")


def register_sterling_tools(mcp):
    """Register Sterling OMS API execution tool."""

    @mcp.tool()
    def call_oms_api(
        api_name: str,
        input_xml: str,
        template_xml: str = "",
        is_flow: bool = False,
        service_name: str = "",
    ) -> dict:
        """Execute a Sterling OMS API via the Interop HTTP Servlet. FINAL execution step.
        
        Preconditions: input_xml and template_xml must come from refine_api_query_with_schema
        (validated input XML + filtered output template). Do not pass raw/unvalidated XML.
        
        Args:
            api_name: Sterling API name (e.g. "getOrderList", "createOrder").
            input_xml: validated XML input (from refine_api_query_with_schema).
            template_xml: filtered output-field template (from refine_api_query_with_schema).
            is_flow: True to invoke a YFS flow instead of a direct API.
            service_name: required when is_flow is True.
        
        Returns: {status_code: 200|400|null, response_xml: str, error: str|None}.
        """
        logger.info(f"[Sterling] Calling API: {api_name}")

        # Strip CDATA wrappers if present (agent may wrap XML in CDATA)
        def strip_cdata(xml_str):
            if xml_str.startswith("<![CDATA[") and xml_str.endswith("]]>"):
                return xml_str[9:-3]  # Remove <![CDATA[ and ]]>
            return xml_str

        clean_input_xml = strip_cdata(input_xml)
        clean_template_xml = strip_cdata(template_xml)

        payload = {
            "YFSEnvironment.progId": _PROG_ID,
            "YFSEnvironment.userId": _USER,
            "YFSEnvironment.password": _PASSWORD,
            "ApiName": api_name,
            "InteropApiName": api_name,
            "IsFlow": "Y" if is_flow else "N",
            "InteropApiData": clean_input_xml,
            "TemplateData": clean_template_xml,
        }

        if service_name:
            payload["ServiceName"] = service_name

        try:
            logger.debug(f"[Sterling] POST to {_INTEROP_URL}")
            resp = httpx.post(_INTEROP_URL, data=payload, timeout=30.0)
            logger.info(f"[Sterling] Response status: {resp.status_code}")

            return {
                "status_code": resp.status_code,
                "response_xml": resp.text,
                "error": None,
            }
        except httpx.RequestError as exc:
            logger.error(f"[Sterling] Request failed: {exc}")
            return {
                "status_code": None,
                "response_xml": "",
                "error": str(exc),
            }

    logger.info("[Sterling] Tool registered: call_oms_api")
