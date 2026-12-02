import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../api'
import type { AgentRun, ReviewRequest } from '../types'

const largeId = '9223372036854775806'
const runId = '9223372036854775805'
const fetchMock = vi.fn<typeof fetch>()

function respond(data: unknown, status = 200) {
  fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ success: true, message: 'success', data }), {
    status,
    headers: { 'Content-Type': 'application/json' },
  }))
}

function latestRequest() {
  const call = fetchMock.mock.calls[fetchMock.mock.calls.length - 1]
  if (!call) throw new Error('Expected a fetch request')
  return { url: call[0], options: call[1] ?? {} }
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => vi.unstubAllGlobals())

describe('backend request contracts', () => {
  it('uses server pagination and safely encodes the complete search keyword', async () => {
    const data = { items: [{ id: largeId, title: '巡检视频' }], total: 37, page: 3, pageSize: 10 }
    respond(data)
    const controller = new AbortController()
    const result = await api.listVideos({ page: 3, pageSize: 10, keyword: '烟雾 & A+B/测试' }, controller.signal)
    const { url, options } = latestRequest()
    const parsed = new URL(String(url), 'http://localhost')
    expect(parsed.pathname).toBe('/api/videos/page')
    expect(Object.fromEntries(parsed.searchParams)).toEqual({
      page: '3', pageSize: '10', keyword: '烟雾 & A+B/测试',
    })
    expect(options.signal).toBe(controller.signal)
    expect(result.total).toBe(37)
    expect(result.items[0]?.id).toBe(largeId)
    expect(new Headers(options.headers).get('Accept')).toBe('application/json')
  })

  it('omits an unspecified keyword rather than sending undefined', async () => {
    respond({ items: [], total: 0, page: 1, pageSize: 20 })
    await api.listVideos({ page: 1, pageSize: 20 })
    expect(String(latestRequest().url)).toBe('/api/videos/page?page=1&pageSize=20')
  })

  it('uploads the original File and text fields without overriding the multipart boundary', async () => {
    const file = new File(['video-bytes'], '巡检.mp4', { type: 'video/mp4' })
    const controller = new AbortController()
    respond({ id: largeId, title: '山林巡检' }, 201)
    const video = await api.uploadVideo({ title: '山林巡检', description: '上午采集', file }, controller.signal)
    const { url, options } = latestRequest()
    expect(url).toBe('/api/videos')
    expect(options.method).toBe('POST')
    expect(options.signal).toBe(controller.signal)
    expect(options.body).toBeInstanceOf(FormData)
    const body = options.body as FormData
    expect(body.get('title')).toBe('山林巡检')
    expect(body.get('description')).toBe('上午采集')
    expect(body.get('file')).toBe(file)
    expect(new Headers(options.headers).has('Content-Type')).toBe(false)
    expect(video.id).toBe(largeId)
  })

  it('keeps large analysis IDs intact across read, start and retry requests', async () => {
    const data = { videoId: largeId, attemptId: runId, status: 'PENDING' }
    respond(data)
    expect((await api.getAnalysis(largeId)).attemptId).toBe(runId)
    expect(latestRequest().url).toBe(`/api/videos/${largeId}/analysis`)
    respond(data, 202)
    await api.startAnalysis(largeId)
    expect(latestRequest().url).toBe(`/api/videos/${largeId}/analysis`)
    expect(latestRequest().options.method).toBe('POST')
    respond(data, 202)
    await api.retryAnalysis(largeId)
    expect(latestRequest().url).toBe(`/api/videos/${largeId}/analysis/retry`)
    expect(latestRequest().options.method).toBe('POST')
  })

  it('reads incident snapshots and the review state object without flattening history', async () => {
    const controller = new AbortController()
    respond([{ id: largeId }])
    expect((await api.listIncidents(controller.signal))[0]?.id).toBe(largeId)
    expect(latestRequest().url).toBe('/api/fire-incidents')
    expect(latestRequest().options.signal).toBe(controller.signal)
    respond({ id: largeId, analysisTaskId: runId, evidence: [] })
    expect((await api.getIncident(largeId, controller.signal)).analysisTaskId).toBe(runId)
    expect(latestRequest().url).toBe(`/api/fire-incidents/${largeId}`)
    expect(latestRequest().options.signal).toBe(controller.signal)
    respond({ status: 'CONFIRMED', latestReviewId: runId, history: [{ id: runId, caseId: largeId }] })
    const reviews = await api.listReviews(largeId, controller.signal)
    expect(latestRequest().url).toBe(`/api/fire-incidents/${largeId}/reviews`)
    expect(latestRequest().options.signal).toBe(controller.signal)
    expect(reviews.latestReviewId).toBe(runId)
    expect(reviews.history[0]?.caseId).toBe(largeId)
  })

  it('submits a deliberate human review with snapshot and optimistic concurrency IDs', async () => {
    const review: ReviewRequest = {
      snapshotHash: 'a'.repeat(64), expectedReviewId: runId, status: 'FALSE_POSITIVE',
      reviewer: '复核员', note: '对照关键帧确认是薄雾', falsePositiveReason: 'fog', humanConfirmed: true,
    }
    respond({ status: 'FALSE_POSITIVE', latestReviewId: largeId, history: [] }, 201)
    await api.submitReview(largeId, review)
    const { url, options } = latestRequest()
    expect(url).toBe(`/api/fire-incidents/${largeId}/reviews`)
    expect(options.method).toBe('POST')
    expect(new Headers(options.headers).get('X-Review-Intent')).toBe('human-review')
    expect(new Headers(options.headers).get('Content-Type')).toBe('application/json')
    expect(JSON.parse(String(options.body))).toEqual(review)
    expect(JSON.parse(String(options.body)).expectedReviewId).toBe(runId)
  })

  it('uses case-scoped Agent run endpoints and retains both IDs', async () => {
    const run = { id: runId, caseId: largeId, status: 'PENDING', trace: null }
    respond([run])
    expect((await api.listAgentRuns(largeId))[0]?.id).toBe(runId)
    expect(latestRequest().url).toBe(`/api/fire-incidents/${largeId}/agent-runs`)
    respond(run, 202)
    await api.startAgentRun(largeId)
    expect(latestRequest().options.method).toBe('POST')
    expect(latestRequest().url).toBe(`/api/fire-incidents/${largeId}/agent-runs`)
    respond(run)
    expect((await api.getAgentRun(largeId, runId)).caseId).toBe(largeId)
    expect(latestRequest().url).toBe(`/api/fire-incidents/${largeId}/agent-runs/${runId}`)
  })
})

describe('error and cancellation behavior', () => {
  it('preserves HTTP 409 and the conflict message for refresh-and-review UI', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({
      success: false, message: '复核状态已变化，请重新读取后再提交', data: null,
    }), { status: 409 }))
    await expect(api.submitReview(largeId, {
      snapshotHash: 'a'.repeat(64), expectedReviewId: runId, status: 'CONFIRMED',
      reviewer: '复核员', note: '核对关键帧', falsePositiveReason: null, humanConfirmed: true,
    })).rejects.toMatchObject({
      name: 'ApiError', status: 409, message: '复核状态已变化，请重新读取后再提交',
    })
  })

  it('rejects unsuccessful business responses even when HTTP is successful', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({
      success: false, message: '事件不存在', data: null,
    }), { status: 200 }))
    await expect(api.getIncident(largeId)).rejects.toMatchObject({ status: 200, message: '事件不存在' })
  })

  it('reports non-JSON server failures without exposing an HTML error body', async () => {
    fetchMock.mockResolvedValueOnce(new Response('<html>proxy failure</html>', { status: 502 }))
    await expect(api.listIncidents()).rejects.toMatchObject({ status: 502, message: '请求失败（502）' })
  })

  it('rejects a raw data object where an ApiResult envelope is required', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ id: largeId })))
    await expect(api.getIncident(largeId)).rejects.toMatchObject({ status: 200, message: '服务器响应格式无效' })
  })

  it('passes AbortSignal through and preserves the cancellation error', async () => {
    const controller = new AbortController()
    fetchMock.mockImplementationOnce((_url, options) => new Promise((_resolve, reject) => {
      options?.signal?.addEventListener('abort', () => reject(controller.signal.reason), { once: true })
    }))
    const pending = api.getAnalysis(largeId, controller.signal)
    controller.abort()
    await expect(pending).rejects.toBe(controller.signal.reason)
    expect(latestRequest().options.signal).toBe(controller.signal)
  })

  it('exposes transport failures as ApiError without leaking low-level error text', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('sensitive transport detail'))
    await expect(api.listIncidents()).rejects.toMatchObject({
      name: 'ApiError', status: 0, message: '网络请求失败，请检查连接后重试',
    })
  })
})

class TestEventSource {
  static latest: TestEventSource
  readonly listeners = new Map<string, (event: MessageEvent<string>) => void>()
  readonly close = vi.fn()
  onerror: (() => void) | null = null
  constructor(readonly url: string) { TestEventSource.latest = this }
  addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(type, listener)
  }
  emit(data: unknown) {
    this.listeners.get('run')?.(new MessageEvent('run', { data: JSON.stringify(data) }))
  }
}

describe('Agent SSE snapshots', () => {
  beforeEach(() => vi.stubGlobal('EventSource', TestEventSource))

  it('listens for raw run events, keeps IDs intact and closes after a terminal snapshot', () => {
    const onRun = vi.fn<(run: AgentRun) => void>()
    const onError = vi.fn()
    const close = api.subscribeAgentRun(largeId, runId, onRun, onError)
    const source = TestEventSource.latest
    expect(source.url).toBe(`/api/fire-incidents/${largeId}/agent-runs/${runId}/stream`)
    expect([...source.listeners.keys()]).toEqual(['run'])
    source.emit({ id: runId, caseId: largeId, status: 'PENDING', trace: null })
    expect(onRun.mock.calls[0]?.[0].id).toBe(runId)
    expect(source.close).not.toHaveBeenCalled()
    source.emit({ id: runId, caseId: largeId, status: 'COMPLETED', trace: null })
    expect(onRun).toHaveBeenCalledTimes(2)
    expect(source.close).toHaveBeenCalledOnce()
    close()
    source.emit({ id: runId, caseId: largeId, status: 'PENDING' })
    expect(onRun).toHaveBeenCalledTimes(2)
    expect(source.close).toHaveBeenCalledOnce()
    expect(onError).not.toHaveBeenCalled()
  })

  it('rejects mismatched case identities instead of applying another incident snapshot', () => {
    const onRun = vi.fn()
    const onError = vi.fn()
    api.subscribeAgentRun(largeId, runId, onRun, onError)
    TestEventSource.latest.emit({ id: runId, caseId: '123', status: 'PENDING' })
    expect(onRun).not.toHaveBeenCalled()
    expect(onError).toHaveBeenCalledWith(expect.any(ApiError))
    expect(TestEventSource.latest.close).toHaveBeenCalledOnce()
  })

  it('rejects incorrectly wrapped SSE data and reports disconnection only once', () => {
    const onError = vi.fn()
    api.subscribeAgentRun(largeId, runId, vi.fn(), onError)
    TestEventSource.latest.emit({ success: true, data: { id: runId, caseId: largeId, status: 'PENDING' } })
    TestEventSource.latest.onerror?.()
    expect(onError).toHaveBeenCalledOnce()
    expect(TestEventSource.latest.close).toHaveBeenCalledOnce()
  })

  it('closes a failed stream so callers can switch to durable GET polling', () => {
    const onError = vi.fn()
    api.subscribeAgentRun(largeId, runId, vi.fn(), onError)
    TestEventSource.latest.onerror?.()
    expect(onError).toHaveBeenCalledWith(expect.any(ApiError))
    expect(TestEventSource.latest.close).toHaveBeenCalledOnce()
  })
})
