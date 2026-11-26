import { MossInference } from '@moss-js/moss'

const client = new MossInference(process.env.MOSS_PROJECT_ID!, process.env.MOSS_PROJECT_KEY!)
const task = await client.tasks.run({
  goal: 'Find the opening hours of the city library.',
  environment: { type: 'browser' },
  limits: { max_runtime_seconds: 300, max_cost_usd: 0.25 },
})
console.log(task.status, task.status === 'completed' ? task.result?.output_text : task.error)
