import { MossInference } from '@moss-js/moss'

const client = new MossInference(process.env.MOSS_PROJECT_ID!, process.env.MOSS_PROJECT_KEY!)
const stream = await client.responses.create({
  instructions: 'You are the support agent for Acme.',
  input: 'Do you ship to Canada?',
  indexes: ['faq'],
  stream: true,
})
let text = ''
for await (const event of stream) {
  if (event.type === 'response.output_text.delta') text += event.delta ?? ''
  if (text.includes('.')) break
}
console.log(text)
