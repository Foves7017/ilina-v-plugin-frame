from fastmcp import FastMCP, Context

mcp = FastMCP('Ilina-v-plugin-frame')
mcp_app = mcp.http_app(path='/', transport='streamable-http')
