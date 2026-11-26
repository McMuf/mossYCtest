import asyncio
import os

from moss import MossInference

client = MossInference(os.environ["MOSS_PROJECT_ID"], os.environ["MOSS_PROJECT_KEY"])


async def main():
    stream = await client.responses.create(
        instructions="You are the support agent for Acme.",
        input="Do you ship to Canada?",
        indexes=["faq"],
        stream=True,
    )
    text = ""
    async with stream:
        async for event in stream:
            if event.type == "response.output_text.delta":
                text += event.delta
                if "." in text:
                    break
    print(text)


asyncio.run(main())
