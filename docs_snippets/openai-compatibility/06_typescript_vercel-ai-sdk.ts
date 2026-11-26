import { createOpenAI } from '@ai-sdk/openai'
import { generateText } from 'ai'

const moss = createOpenAI({
  baseURL: 'https://inference.moss.dev/v1',
  apiKey: `${process.env.MOSS_PROJECT_ID}:${process.env.MOSS_PROJECT_KEY}`,
  headers: { 'X-Moss-Indexes': 'faq' },
})
const { text } = await generateText({
  model: moss.chat('moss/fastlane-1'),
  system: 'You are the support agent for Acme.',
  prompt: 'Do you ship to Canada?',
})
console.log(text)
