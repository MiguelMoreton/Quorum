"""Cliente MCP y buscador stdio. Se ejecuta con el SDK 1.x en un proceso aparte."""
import asyncio
from contextlib import AsyncExitStack
import json
import os
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client
from mcp.server.fastmcp import FastMCP
from quorum import red

server = FastMCP("Investigación")


@server.tool()
def buscar(query:str,kind:str="web")->str:
    """Busca webs, news o papers. Devuelve títulos y enlaces."""
    return json.dumps(red.search(query,kind),ensure_ascii=False)


@server.tool()
def leer(url:str,offset:int=0)->str:
    """Lee 3400 caracteres de una web pública desde offset."""
    return red.page_text(url)[offset:offset+3400]


@server.tool()
def tabla(csv:str)->str:
    """Convierte CSV con cabeceras en filas JSON."""
    from csv import DictReader
    from io import StringIO
    if "\n" not in csv and "\\n" in csv:
        csv=csv.replace("\\n","\n")
    return json.dumps(list(DictReader(StringIO(csv))),ensure_ascii=False)


async def call(config,tool,args):
    async with AsyncExitStack() as stack:
        if "url" in config:
            headers={}
            if config.get("bearer_env"):
                credential=os.getenv(config["bearer_env"])
                if not credential:
                    raise ValueError("Configura "+config["bearer_env"]+" o lee directamente la documentación oficial.")
                headers["Authorization"]="Bearer "+credential
            transport=streamablehttp_client(red.validate(config["url"]),headers=headers)
        else:
            command=config.get("command",sys.executable)
            argv=config.get("args",["-X","utf8","-m","quorum.puente","serve"])
            env={k:os.environ[k] for k in config.get("pass_env",[])}
            transport=stdio_client(StdioServerParameters(command=command,args=argv,env=env))
        streams=await stack.enter_async_context(transport)
        client=await stack.enter_async_context(ClientSession(*streams[:2]))
        await client.initialize()
        if not tool:
            return {t.name:t.inputSchema for t in (await client.list_tools()).tools}
        result=await client.call_tool(tool,args)
        value="\n".join(i.text for i in result.content if i.type=="text")
        if result.isError:
            raise ValueError(value[:450])
        return value


if __name__=="__main__":
    if sys.argv[1:] == ["serve"]:
        server.run(transport="stdio")
    else:
        print(json.dumps(asyncio.run(call(*json.load(sys.stdin)))))
