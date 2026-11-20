from fastmcp import FastMCP, Context

mcp = FastMCP('IlinaGUI-IV')
mcp_app = mcp.http_app(path='/', transport='streamable-http')
