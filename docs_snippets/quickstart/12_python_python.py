import asyncio
import os

from moss import DocumentInfo, MossClient, MossInference

client = MossClient(os.environ["MOSS_PROJECT_ID"], os.environ["MOSS_PROJECT_KEY"])
inference = MossInference(os.environ["MOSS_PROJECT_ID"], os.environ["MOSS_PROJECT_KEY"])

documents = [
    DocumentInfo(id="doc1", text="How do I track my order? You can track your order by logging into your account.", metadata={"category": "shipping"}),
    DocumentInfo(id="doc2", text="What is your return policy? We offer a 30-day return policy for most items.", metadata={"category": "returns"}),
    DocumentInfo(id="doc3", text="How can I change my shipping address? Contact our customer service team.", metadata={"category": "support"}),
    DocumentInfo(id="doc4", text="Do you ship to Canada? Yes, we ship to Canada and the US. Delivery takes 5 to 7 business days.", metadata={"category": "shipping"}),
]


async def main():
    await client.create_index("faq", documents, "moss-minilm")
    response = await inference.responses.create(
        instructions="You are the support agent for Acme.",
        input="Do you ship to Canada?",
        indexes=["faq"],
    )
    print(response.output_text)


asyncio.run(main())
