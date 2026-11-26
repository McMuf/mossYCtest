import asyncio
import os

from moss import MossInference

client = MossInference(os.environ["MOSS_PROJECT_ID"], os.environ["MOSS_PROJECT_KEY"])


async def main():
    task = await client.tasks.run(
        goal="Find the opening hours of the city library.",
        environment={"type": "browser"},
        limits={"max_runtime_seconds": 300, "max_cost_usd": 0.25},
    )
    if task.status == "completed":
        print(task.result.output_text)
    else:
        print(task.status, task.error)


asyncio.run(main())
