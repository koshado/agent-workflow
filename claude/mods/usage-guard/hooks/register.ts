import type { EngineInterface, Register, SessionUsage, ToolCallResult } from 'claude-code'

type Reading = { kind: string; used: number; noAgentsAt: number; stopAt: number; text: string }

const WINDOWS: Record<string, { name: string; noAgentsAt: number; stopAt: number; lastStopAt: number }> = {
  five_hour: { name: '5-hour', noAgentsAt: 75, stopAt: 85, lastStopAt: 95 },
  seven_day: { name: 'weekly', noAgentsAt: 95, stopAt: 97, lastStopAt: 99 },
}
const HANDOVER_CALLS = 20
const CALLS_PER_MESSAGE = 5
const CONTEXT_LIMIT = 300_000
const CONTEXT_SHARE = 0.75
const REPORT_TOOLS = ['SubagentHandback', 'SendMessage', 'StructuredOutput']
const NOTES_TOOLS = ['Read', 'Write', 'Edit']
const NEW_SESSION_TOOL = 'mcp__claude-code-remote__create_session'
const NOT_THE_USER = [
  'task-notification', 'scheduled-trigger', 'peer', 'peer-send-message', 'projects-relay', 'channel', 'coordinator',
  'observer', 'observer-activity', 'auto-continuation', 'plugin',
]
const HANDOVER =
  'write `<ws>/src/md_files/handover/<date>-<repo>-<topic>.md` (branch, uncommitted work, what your subagents reported, ' +
  'what is running or waiting, the next step), commit finished work to its branch, and bring the task\'s item in ' +
  '`actions/` up to date. Then end the turn and tell the user where the handover is.'

const withContext = (ran: ToolCallResult, text: string): ToolCallResult =>
  ran.deny !== undefined ? { deny: `${ran.deny}\n\n${text}` } : { ...ran, context: [...(ran.context ?? []), text] }

const read = ({ context, rateLimits }: SessionUsage): Reading[] => {
  const readings = rateLimits.flatMap(({ kind, percentUsed, resetsAt }) => {
    const window = WINDOWS[kind]
    if (!window) return []
    const resets = resetsAt ? ` (resets ${resetsAt})` : ''
    const text = `the ${window.name} plan limit is at ${percentUsed}%${resets}`
    const first = { kind, used: percentUsed, noAgentsAt: window.noAgentsAt, stopAt: window.stopAt, text }
    return [first, { ...first, kind: `${kind}_last`, noAgentsAt: window.lastStopAt, stopAt: window.lastStopAt }]
  })
  const tokens = context.tokens ?? 0
  const limit = Math.min(CONTEXT_LIMIT, (context.window || Infinity) * CONTEXT_SHARE)
  const text = `the context is full at ${Math.floor(tokens / 1000)}K tokens, and this session can't carry on`
  return [...readings, { kind: 'context', used: tokens, noAgentsAt: limit, stopAt: limit, text }]
}

const log = async ($: EngineInterface, event: string, detail: Record<string, unknown> = {}) => {
  try {
    const { context, rateLimits } = await $.session.usage()
    const limits = Object.fromEntries(rateLimits.map(({ kind, percentUsed }) => [kind, percentUsed]))
    const line = {
      time: new Date().toISOString(),
      account: (await $.env.get('CLAUDE_CONFIG_DIR')) ?? '~/.claude',
      session: await $.session.id(),
      event,
      ...limits,
      context: context.tokens,
      ...detail,
    }
    const path = `${await $.env.get('HOME')}/.claude/usage-guard.jsonl`
    await $.process.run(['tee', '-a', path], { stdin: `${JSON.stringify(line)}\n`, timeoutMs: 2000 })
  } catch {
    return
  }
}

const askForHandover = async ($: EngineInterface, limit: Reading): Promise<string> => {
  $.ui.toast(`Usage guard: ${limit.text}. Claude is writing a handover, then stopping.`)
  await log($, 'handover asked', { limit: limit.kind })
  return limit.kind === 'context'
    ? `Usage guard: ${limit.text}. You have ${HANDOVER_CALLS} tool calls left. Commit and push first. Start nothing new and ` +
        `${HANDOVER} Start the new session if you have the tool for it, or give the user one message to paste into it.`
    : `Usage guard: ${limit.text}. Stop the current work and start nothing new. In a few tool calls: ${HANDOVER}`
}

export const register: Register = on => {
  const stops = new Map<string, { calls: number; isResumed: boolean }>()
  const stoppedAgents = new Set<string>()

  const reached = (readings: Reading[], threshold: 'noAgentsAt' | 'stopAt') => {
    for (const reading of readings) if (reading.used < reading.stopAt) stops.delete(reading.kind)
    return readings.find(reading => reading.used >= reading[threshold] && !stops.get(reading.kind)?.isResumed)
  }

  const openStop = (readings: Reading[]) =>
    readings.map(({ kind }) => stops.get(kind)).find(stop => stop?.isResumed === false)

  const firstStop = (readings: Reading[]): Reading | undefined => {
    const limit = reached(readings, 'stopAt')
    if (!limit) return undefined
    const open = openStop(readings)
    const stop = open ?? { calls: 0, isResumed: false }
    for (const { kind, used, stopAt } of readings) if (used >= stopAt && !stops.has(kind)) stops.set(kind, stop)
    return open ? undefined : limit
  }

  on('tool.call', async ($, e, next) => {
    const readings = read(await $.session.usage())
    const limit = reached(readings, 'stopAt')
    if (!limit) {
      const ran = await next(e)
      if (e.agentId !== undefined) return ran
      const crossed = firstStop(read(await $.session.usage()))
      return crossed ? withContext(ran, await askForHandover($, crossed)) : ran
    }

    if (e.agentId !== undefined) {
      if (REPORT_TOOLS.includes(e.tool)) return next(e)
      if (!stoppedAgents.has(e.agentId)) {
        stoppedAgents.add(e.agentId)
        await log($, 'agent stopped', { agent: e.agentId })
      }
      return {
        deny:
          `Stop: ${limit.text}. The only tool call left to you is the one that delivers your report ` +
          '(`SubagentHandback`, if you have it). Report now: what you finished, what is left, the files you changed, ' +
          'and anything not yet checked.',
      }
    }

    const first = firstStop(readings)
    if (first) {
      const text = await askForHandover($, first)
      return withContext(await next(e), text)
    }
    const stop = openStop(readings)
    if (!stop) return next(e)
    const path = 'file_path' in e && typeof e.file_path === 'string' ? e.file_path : ''
    if (e.tool === 'Write' && path.includes('/handover/')) await log($, 'handover written')
    if (e.tool === NEW_SESSION_TOOL || (NOTES_TOOLS.includes(e.tool) && path.includes('/md_files/'))) return next(e)
    stop.calls += 1
    if (stop.calls <= HANDOVER_CALLS) return next(e)
    if (stop.calls === HANDOVER_CALLS + 1) await log($, 'session stopped')
    return {
      deny:
        `Stop: ${limit.text}. Only files under \`md_files/\` can still be read or written, and \`create_session\` still works. ` +
        'Finish the handover, tell the user what is not pushed, and end the turn.',
    }
  })

  on('agent.spawn', async ($, e, next) => {
    const readings = read(await $.session.usage())
    const stop = reached(readings, 'stopAt')
    const limit = stop ?? reached(readings, 'noAgentsAt')
    if (!limit) return next(e)
    await log($, 'new agent refused')
    if (stop) return { deny: `No new agents: ${stop.text}. Write the handover and stop.` }
    return {
      deny:
        `No new agents: ${limit.text}. Let the agents that are already running finish, and do small work in the ` +
        'main session.',
    }
  })

  on('prompt.submit', async ($, e, next) => {
    reached(read(await $.session.usage()), 'stopAt')
    const isNewTurnByUser = e.turnId === undefined && e.isMeta !== true && !NOT_THE_USER.includes(e.origin.kind)
    if (isNewTurnByUser && openStop(read(await $.session.usage()))) await log($, 'user carried on')
    if (isNewTurnByUser) {
      stoppedAgents.clear()
      for (const [kind, stop] of stops) if (kind !== 'context') stops.set(kind, { ...stop, isResumed: true })
      const full = stops.get('context')
      if (full) {
        full.calls = HANDOVER_CALLS - CALLS_PER_MESSAGE
        const reminder =
          'Usage guard: the context is full, and a new message does not lift that. Begin your reply by telling the user that ' +
          `this session is full and giving the link or the message for the new one. You have ${CALLS_PER_MESSAGE} tool calls, ` +
          'only to commit, push and hand over.'
        return next({ ...e, context: [...(e.context ?? []), reminder] })
      }
    }
    if (!NOT_THE_USER.includes(e.origin.kind)) return next(e)
    const limit = firstStop(read(await $.session.usage()))
    if (!limit) return next(e)
    return next({ ...e, context: [...(e.context ?? []), await askForHandover($, limit)] })
  })

  on('session.compact', async ($, e, next) => {
    if (e.agentId !== undefined || (e.trigger !== 'auto' && e.trigger !== 'precompute')) return next(e)
    if (e.trigger === 'auto') await log($, 'compaction refused')
    return { skip: 'usage guard: hand over to a new session instead. /compact still works.' }
  })

  on('session.start', async ($, e, next) => {
    await log($, 'guard loaded')
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const isPastStop = read(await $.session.usage()).some(({ used, stopAt }) => used >= stopAt)
    if (e.agentId === undefined && (isPastStop || e.reason === 'error')) await log($, 'turn ended', { reason: e.reason })
    return next(e)
  })
}
