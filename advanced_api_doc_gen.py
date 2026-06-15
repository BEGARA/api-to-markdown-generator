import asyncio
import json
import os
from typing import Dict, Any, Optional
from google import genai
from google.genai import types
from google.genai.errors import APIError

# Ensure you have the SDK installed: pip install google-genai
# Set your environment variable before running: export GEMINI_API_KEY="your-key-here"

class AsyncAPIDocGenerator:
    """
    An advanced, asynchronous documentation engine that leverages Gemini
    to automatically infer and generate missing technical descriptions for API payloads.
    """
    def __init__(self):
        # Initializes the standard modern Google GenAI Client
        # It automatically picks up the GEMINI_API_KEY environment variable
        self.client = genai.Client()
        self.model_name = "gemini-2.5-flash"

    async def _generate_missing_description(self, field_context: str) -> str:
        """
        Asynchronously calls the Gemini engine to infer the technical purpose 
        of an API parameter based on its structural context.
        """
        prompt = (
            f"You are an expert technical writer and API documentation specialist.\n"
            f"Analyze the following API field or context name: '{field_context}'.\n"
            f"Provide a concise, professional, one-sentence description explaining what "
            f"this data field typically represents in a REST API payload. Return ONLY the description text."
        )
        
        try:
            # client.aio exposes the asynchronous non-blocking engine
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2, # Low temperature ensures deterministic, professional output
                    max_output_tokens=100
                )
            )
            return response.text.strip() if response.text else "Generated description unavailable."
        except APIError as api_err:
            print(f"⚠️ Gemini API Error during generation: {api_err}")
            return "Automatically generated description failed due to upstream API error."
        except Exception as e:
            print(f"⚠️ Unexpected system error: {str(e)}")
            return "Description could not be resolved."

    async def generate_markdown_docs(self, raw_data: Dict[str, Any]) -> str:
        """
        Parses raw API JSON data, scans for missing values, fetches them concurrently 
        via LLM asynchronous requests, and generates production-ready Markdown.
        """
        endpoint: str = raw_data.get("endpoint", "/api/v1/resource")
        method: str = raw_data.get("method", "GET").upper()
        
        # Scenario A: Main description is missing
        description: str = raw_data.get("description", "")
        if not description:
            print(f"🔍 Base description missing for {endpoint}. Requesting AI synthesis...")
            description = await self._generate_missing_description(f"Endpoint: {endpoint}, Method: {method}")

        headers: Dict[str, Any] = raw_data.get("headers", {})
        request_body: Dict[str, Any] = raw_data.get("request_body", {})
        responses: Dict[str, Any] = raw_data.get("responses", {})

        # Begin assembly of markdown syntax string
        markdown = f"# API Endpoint Documentation\n\n"
        markdown += f"## `{method}` {endpoint}\n\n"
        markdown += f"**Description:** {description}\n\n"

        # Headers Section Parsing
        markdown += "### Request Headers\n"
        if headers:
            markdown += "| Header | Type | Description |\n| --- | --- | --- |\n"
            for key in headers.keys():
                markdown += f"| {key} | string | Pass valid values for {key} request routing. |\n"
        else:
            markdown += "None required.\n"
        markdown += "\n"

        # Request Body Parsing
        if method in ["POST", "PUT", "PATCH"] and request_body:
            markdown += "### Request Body (JSON Data Structure)\n"
            markdown += "```json\n"
            markdown += json.dumps(request_body, indent=2)
            markdown += "\n
```\n\n"

        # Responses Section Parsing with Concurrent LLM Tasks
        markdown += "### Responses & Structural Contexts\n\n"
        ai_tasks = []
        status_codes = []

        # Gather targets that require enrichment text
        for status, resp_data in responses.items():
            resp_desc = resp_data.get("description", "")
            if not resp_desc:
                # Queue up concurrent async requests to process all missing status blocks simultaneously
                context_str = f"HTTP Status Code {status} for route {endpoint}"
                ai_tasks.append(self._generate_missing_description(context_str))
                status_codes.append(status)
            else:
                # Placeholder future results for data that doesn't need AI synthesis
                fut = asyncio.Future()
                fut.set_result(resp_desc)
                ai_tasks.append(fut)
                status_codes.append(status)

        # Resolve all tasks concurrently across network loop threads
        resolved_descriptions = await asyncio.gather(*ai_tasks)

        # Write resolved blocks into main Markdown body
        for status, desc in zip(status_codes, resolved_descriptions):
            resp_data = responses[status]
            markdown += f"#### 🟢 Status {status}\n" if status.startswith("2") else f"#### 🔴 Status {status}\n"
            markdown += f"**AI Inferred Context:** {desc}\n\n"
            if "body" in resp_data:
                markdown += "```json\n"
                markdown += json.dumps(resp_data["body"], indent=2)
                markdown += "\n
```\n\n"

        return markdown


async def main():
    # Notice that "description" and response status "400 description" are completely blank. 
    # The tool will catch this and call Gemini to fill them in automatically.
    incomplete_api_payload = {
        "endpoint": "/api/v2/analytics/dashboard",
        "method": "POST",
        "description": "", 
        "headers": {
            "Authorization": "Bearer <token>"
        },
        "request_body": {
            "metrics_scope": "weekly_aggregates",
            "filter_flags": ["active_users", "revenue_runrate"]
        },
        "responses": {
            "200": {
                "description": "Successfully retrieved consolidated system logging metrics.",
                "body": {
                    "execution_ms": 42,
                    "payload_size_kb": 12.4
                }
            },
            "400": {
                "description": "", 
                "body": {
                    "error": "malformed_scope_param",
                    "code": 40012
                }
            }
        }
    }

    print("🚀 Initializing Asynchronous API Documentation Pipeline...")
    generator = AsyncAPIDocGenerator()
    
    # Process the data asynchronously
    final_output_markdown = await generator.generate_markdown_docs(incomplete_api_payload)
    
    output_filename = "AI_ENRICHED_DOCUMENTATION.md"
    with open(output_filename, "w") as f:
        f.write(final_output_markdown)
    
    print(f"\n✨ Generation Finished! Output written to: {output_filename}")


if __name__ == "__main__":
    # Run the event loop smoothly
    asyncio.run(main())