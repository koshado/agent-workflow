import { expect, test } from 'claude-code/testing'

const RESETS = '2099-01-01T00:00:00Z'
const usage = (fiveHour: number, sevenDay = 10) => ({
  value: {
    startedAt: 0,
    context: { window: 1_000_000 },
    rateLimits: [
      { kind: 'five_hour', percentUsed: fiveHour, resetsAt: RESETS },
      { kind: 'seven_day', percentUsed: sevenDay, resetsAt: RESETS },
    ],
  },
})

const engine = (on: any, read: () => unknown, onTool = () => {}, onPrompt = (_: any) => {}) => {
  const toasts: string[] = []
  on('session.usage', () => read())
  on('ui.toast', (_: unknown, e: any) => (toasts.push(e.text), { value: undefined }))
  on('tool.call', () => (onTool(), { result: {} }))
  on('agent.spawn', () => ({ model: 'opus' }))
  on('prompt.submit', (_: unknown, e: any) => (onPrompt(e), { text: e.text }))
  return toasts
}
const bash = { tool: 'Bash', command: 'ls' } as const

test('below both limits nothing changes', async ($: any, on: any) => {
  const toasts = engine(on, () => usage(84.9, 96.9))
  const ran = await $.tool.call(bash)
  expect(ran.deny).toBe(undefined)
  expect(ran.context).toBe(undefined)
  expect(toasts.length).toBe(0)
})

for (const [name, reading] of [['5-hour', usage(95)], ['weekly', usage(10, 99)]] as const) {
  test(`the ${name} limit asks once for a handover, then stops`, async ($: any, on: any) => {
    const toasts = engine(on, () => reading)
    const first = await $.tool.call(bash)
    expect(first.deny).toBe(undefined)
    expect(first.context.join()).toMatch(new RegExp(`${name} plan limit`))
    expect(first.context.join()).toMatch(/handover/)
    for (let i = 0; i < 20; i++) {
      const ran = await $.tool.call(bash)
      expect(ran.deny).toBe(undefined)
      expect(ran.context).toBe(undefined)
    }
    expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
    expect(toasts.length).toBe(1)
  })
}

test('a subagent is stopped at once but can still report', async ($: any, on: any) => {
  engine(on, () => usage(96))
  expect((await $.tool.call({ ...bash, agentId: 'a1' })).deny).toMatch(/SubagentHandback/)
  expect((await $.tool.call({ tool: 'SendMessage', to: 'main', message: 'done', agentId: 'a1' })).deny).toBe(undefined)
})

test('no new agents start past the limit', async ($: any, on: any) => {
  let reading = usage(50)
  engine(on, () => reading)
  const spawn = { tool_use_id: 't', prompt: 'p', description: 'd', subagentType: 'general-purpose' }
  expect((await $.agent.spawn(spawn)).deny).toBe(undefined)
  reading = usage(97)
  expect((await $.agent.spawn(spawn)).deny).toMatch(/No new agents/)
})

test('from 75% no new agents start, but running work carries on', async ($: any, on: any) => {
  let reading = usage(74.9, 94.9)
  const toasts = engine(on, () => reading)
  const spawn = { tool_use_id: 't', prompt: 'p', description: 'd', subagentType: 'general-purpose' }
  expect((await $.agent.spawn(spawn)).deny).toBe(undefined)
  for (const percent of [75, 84.9]) {
    reading = usage(percent)
    expect((await $.agent.spawn(spawn)).deny).toMatch(/already running finish/)
    for (const call of [bash, { ...bash, agentId: 'a1' }]) {
      const ran = await $.tool.call(call)
      expect(ran.deny).toBe(undefined)
      expect(ran.context).toBe(undefined)
    }
  }
  expect(toasts.length).toBe(0)
})

test('from 95% of the weekly limit no new agents start', async ($: any, on: any) => {
  engine(on, () => usage(10, 95))
  const spawn = { tool_use_id: 't', prompt: 'p', description: 'd', subagentType: 'general-purpose' }
  expect((await $.agent.spawn(spawn)).deny).toMatch(/already running finish/)
  expect((await $.tool.call(bash)).deny).toBe(undefined)
})

test('at 85% the handover is asked for', async ($: any, on: any) => {
  engine(on, () => usage(85))
  const spawn = { tool_use_id: 't', prompt: 'p', description: 'd', subagentType: 'general-purpose' }
  expect((await $.agent.spawn(spawn)).deny).toMatch(/Write the handover/)
  expect((await $.tool.call({ ...bash, agentId: 'a1' })).deny).toMatch(/SubagentHandback/)
  expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
})

test('a user message after the stop also allows new agents', async ($: any, on: any) => {
  engine(on, () => usage(91))
  await stopped($)
  await $.prompt.submit({ text: 'continue anyway', wait: false, origin: { kind: 'composer' } })
  const spawn = { tool_use_id: 't', prompt: 'p', description: 'd', subagentType: 'general-purpose' }
  expect((await $.agent.spawn(spawn)).deny).toBe(undefined)
})

const stopped = async ($: any) => {
  for (let i = 0; i < 21; i++) await $.tool.call(bash)
  expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
}

for (const kind of ['composer', 'bridge', 'sdk', 'unclassified']) {
  test(`a ${kind} message lets the session carry on`, async ($: any, on: any) => {
    engine(on, () => usage(97))
    await stopped($)
    await $.prompt.submit({ text: 'continue anyway', wait: false, origin: { kind } })
    const ran = await $.tool.call(bash)
    expect(ran.deny).toBe(undefined)
    expect(ran.context).toBe(undefined)
  })
}

test('a notification or a message typed during the handover does not resume', async ($: any, on: any) => {
  engine(on, () => usage(97))
  await stopped($)
  await $.prompt.submit({ text: 'agent finished', wait: false, origin: { kind: 'task-notification' } })
  await $.prompt.submit({ text: 'idle notice', wait: false, isMeta: true, origin: { kind: 'unclassified' } })
  await $.prompt.submit({ text: 'and this', wait: false, turnId: 't1', origin: { kind: 'composer' } })
  expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
})

test('the notes can be written even after a large parallel batch', async ($: any, on: any) => {
  engine(on, () => usage(97))
  await Promise.all(Array.from({ length: 40 }, () => $.tool.call(bash)))
  expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
  const note = { tool: 'Write', file_path: '/ws/src/md_files/handover/a.md', content: 'x' }
  expect((await $.tool.call(note)).deny).toBe(undefined)
  expect((await $.tool.call({ ...note, file_path: '/ws/src/vision/a.cpp' })).deny).toMatch(/md_files/)
})

test('the next window starts fresh, whatever its reset time reads', async ($: any, on: any) => {
  let reading = usage(97)
  engine(on, () => reading)
  await stopped($)
  reading = usage(3)
  expect((await $.tool.call(bash)).deny).toBe(undefined)
  reading = usage(95)
  expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
})

const context = (tokens?: number, fiveHour = 10, window = 1_000_000) => ({
  value: { ...usage(fiveHour).value, context: { window, tokens } },
})

test('at 300K tokens the handover is asked for once, then the session stops', async ($: any, on: any) => {
  let reading = context(299_999)
  const toasts = engine(on, () => reading)
  expect((await $.tool.call(bash)).context).toBe(undefined)
  reading = context(300_000)
  const batch = await Promise.all(Array.from({ length: 5 }, () => $.tool.call(bash)))
  const asked = batch.filter(ran => ran.context !== undefined)
  expect(asked.length).toBe(1)
  expect(asked[0].context.join()).toMatch(/300K tokens.*handover/)
  for (let i = 0; i < 16; i++) expect((await $.tool.call(bash)).deny).toBe(undefined)
  expect((await $.tool.call(bash)).deny).toMatch(/300K tokens.*end the turn/)
  expect(toasts.length).toBe(1)
})

test('at 300K tokens subagents are stopped and no new ones start, also after a new message', async ($: any, on: any) => {
  engine(on, () => context(300_000))
  const spawn = { tool_use_id: 't', prompt: 'p', description: 'd', subagentType: 'general-purpose' }
  expect((await $.tool.call({ ...bash, agentId: 'a1' })).deny).toMatch(/SubagentHandback/)
  expect((await $.tool.call({ tool: 'SendMessage', to: 'main', message: 'done', agentId: 'a1' })).deny).toBe(undefined)
  expect((await $.agent.spawn(spawn)).deny).toMatch(/No new agents/)
  await stopped($)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  expect((await $.tool.call({ ...bash, agentId: 'a1' })).deny).toMatch(/SubagentHandback/)
  expect((await $.agent.spawn(spawn)).deny).toMatch(/No new agents/)
})

test('after a compaction the next fill asks again', async ($: any, on: any) => {
  let reading = context(310_000)
  engine(on, () => reading)
  expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
  for (const compacted of [undefined, 40_000]) {
    reading = context(compacted)
    expect((await $.tool.call(bash)).context).toBe(undefined)
    reading = context(305_000)
    expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
  }
})

test('a plan limit stop near compaction asks for one handover, not two', async ($: any, on: any) => {
  let reading = context(298_000, 90)
  engine(on, () => reading)
  const ran = await $.tool.call(bash)
  expect(ran.context.length).toBe(1)
  expect(ran.context.join()).toMatch(/5-hour plan limit/)
  reading = context(303_000, 90)
  expect((await $.tool.call(bash)).context).toBe(undefined)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  expect((await $.tool.call(bash)).context).toBe(undefined)
})

test('a plan limit reached during the context handover adds no second one', async ($: any, on: any) => {
  let reading = context(301_000, 80)
  const toasts = engine(on, () => reading)
  expect((await $.tool.call(bash)).context.join()).toMatch(/301K tokens/)
  for (let i = 0; i < 10; i++) await $.tool.call(bash)
  reading = context(302_000, 85)
  for (let i = 0; i < 10; i++) {
    const ran = await $.tool.call(bash)
    expect(ran.deny).toBe(undefined)
    expect(ran.context).toBe(undefined)
  }
  expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
  expect(toasts.length).toBe(1)
})

test('an agent report that wakes the session past the limit asks for the handover once', async ($: any, on: any) => {
  const prompts: any[] = []
  const toasts = engine(on, () => usage(92), undefined, e => prompts.push(e))
  const report = { text: 'agent finished', wait: false, origin: { kind: 'task-notification' } }
  await $.prompt.submit(report)
  await $.prompt.submit(report)
  expect(prompts[0].context.join()).toMatch(/5-hour plan limit.*handover/)
  expect(prompts[1].context).toBe(undefined)
  expect((await $.tool.call(bash)).context).toBe(undefined)
  expect(toasts.length).toBe(1)
})

test('a limit crossed while a tool runs is noticed when it returns', async ($: any, on: any) => {
  let reading = usage(70)
  engine(on, () => reading, () => (reading = usage(90)))
  expect((await $.tool.call(bash)).context.join()).toMatch(/5-hour plan limit.*handover/)
  expect((await $.tool.call(bash)).context).toBe(undefined)
})

test('a subagent whose own call crosses the limit does not use up the request', async ($: any, on: any) => {
  let reading = usage(70)
  engine(on, () => reading, () => (reading = usage(90)))
  expect((await $.tool.call({ ...bash, agentId: 'a1' })).context).toBe(undefined)
  expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
})

test('the log shows a stop from the request to the end of the turn', async ($: any, on: any) => {
  const lines: any[] = []
  engine(on, () => usage(86))
  on('session.id', () => ({ value: 's1' }))
  on('env.get', () => ({ value: '/home/me' }))
  on('process.run', (_: unknown, e: any) => {
    expect(e.argv).toEqual(['tee', '-a', '/home/me/.claude/usage-guard.jsonl'])
    lines.push(JSON.parse(e.init?.stdin ?? e.stdin))
    return { value: { exitCode: 0, stdout: '', stderr: '' } }
  })
  await $.tool.call({ ...bash, agentId: 'a1' })
  await $.tool.call({ ...bash, agentId: 'a1' })
  await $.tool.call(bash)
  await $.tool.call({ tool: 'Write', file_path: '/ws/src/md_files/handover/a.md', content: 'x' })
  expect(lines.map(({ event }) => event)).toEqual(['agent stopped', 'handover asked', 'handover written'])
  expect(lines[1].five_hour).toBe(86)
  expect(lines[1].session).toBe('s1')
})

for (const [name, first, late] of [['5-hour', [86], [95]], ['weekly', [10, 98], [10, 99]]] as const) {
  test(`after "carry on" the ${name} limit stops the session once more`, async ($: any, on: any) => {
    let reading = usage(first[0], first[1])
    engine(on, () => reading)
    await stopped($)
    await $.prompt.submit({ text: 'carry on', wait: false, origin: { kind: 'composer' } })
    expect((await $.tool.call(bash)).context).toBe(undefined)
    reading = usage(late[0], late[1])
    expect((await $.tool.call({ ...bash, agentId: 'a1' })).deny).toMatch(/SubagentHandback/)
    expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
    await $.prompt.submit({ text: 'carry on', wait: false, origin: { kind: 'composer' } })
    expect((await $.tool.call(bash)).deny).toBe(undefined)
  })
}

test('a new message in a full session gives five calls for the handover and a reminder each time', async ($: any, on: any) => {
  const prompts: any[] = []
  engine(on, () => context(300_000), undefined, e => prompts.push(e))
  await stopped($)
  for (let message = 1; message <= 2; message++) {
    await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
    expect(prompts.at(-1).context.join()).toMatch(/this session is full/)
    for (let i = 0; i < 5; i++) expect((await $.tool.call(bash)).deny).toBe(undefined)
    expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
  }
  expect((await $.tool.call({ tool: 'mcp__claude-code-remote__create_session' })).deny).toBe(undefined)
})

test('a message sent early in the handover also leaves five calls', async ($: any, on: any) => {
  engine(on, () => context(300_000))
  for (let i = 0; i < 3; i++) await $.tool.call(bash)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  for (let i = 0; i < 5; i++) expect((await $.tool.call(bash)).deny).toBe(undefined)
  expect((await $.tool.call(bash)).deny).toMatch(/end the turn/)
})

test('a message lifts a plan limit that shares the stop, but not the full context', async ($: any, on: any) => {
  let reading = context(300_000, 90)
  engine(on, () => reading)
  await stopped($)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  for (let i = 0; i < 5; i++) await $.tool.call(bash)
  expect((await $.tool.call(bash)).deny).toMatch(/context is full/)
  reading = context(40_000, 90)
  for (let i = 0; i < 25; i++) expect((await $.tool.call(bash)).deny).toBe(undefined)
})

test('a model with a smaller window stops at three quarters of it', async ($: any, on: any) => {
  let reading = context(149_999, 10, 200_000)
  engine(on, () => reading)
  expect((await $.tool.call(bash)).context).toBe(undefined)
  reading = context(150_000, 10, 200_000)
  expect((await $.tool.call(bash)).context.join()).toMatch(/handover/)
})

test('only the user can compact the main conversation', async ($: any, on: any) => {
  engine(on, () => context(350_000))
  const messages = [{ role: 'user', text: 'hi', toolUses: [] }]
  on('session.compact', () => ({ messages }))
  for (const trigger of ['auto', 'precompute']) {
    expect((await $.session.compact({ trigger, messages })).skip).toMatch(/new session/)
    expect((await $.session.compact({ trigger, messages, agentId: 'a1' })).skip).toBe(undefined)
  }
  expect((await $.session.compact({ trigger: 'manual', messages })).skip).toBe(undefined)
})
