import type { Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'
export const videoId = '9223372036854775806'
export const caseId = '9223372036854775805'
export const snapshotHash = 'a'.repeat(64)
export const videos = Array.from({ length: 10 }, (_, i) => ({ id: i === 0 ? videoId : `200${i}`, title: i === 0 ? '北线巡检 · 林缘疑似烟雾' : `林区巡检视频 ${i + 1}`, description: '浏览器交互测试样例，不是生产检测结果', originalFilename: `forest-${i + 1}.mp4`, fileSize: 12742832 + i * 120000, contentType: 'video/mp4', status: 'NORMAL', createdAt: `2026-11-30T09:${String(30 - i).padStart(2, '0')}:00`, updatedAt: '2026-11-30T09:30:00' }))
const analysis = (id: string, status = 'COMPLETED') => ({ videoId: id, attemptId: status === 'NOT_STARTED' ? null : '9223372036854775804', taskId: 'fixture-task', status, errorMessage: status === 'FAILED' ? '推理服务暂不可用' : null, submittedAt: null, startedAt: null, completedAt: status === 'COMPLETED' ? '2026-11-30T09:36:00' : null, smokeDetected: true, fps: 25, frameCount: 1500, durationSec: 60, positiveFrameCount: 32, positiveFrameRatio: .0213, firstDetectionSec: 12.4, lastDetectionSec: 19.8, maxConfidence: .93, meanConfidence: .87, annotatedVideoUrl: null, detectionResultsUrl: null, firstKeyframeUrl: null, maxKeyframeUrl: null, lastKeyframeUrl: null })
export const incident = { id: caseId, videoId, analysisTaskId: '9223372036854775804', videoTitle: videos[0]!.title, originalFilename: 'forest-1.mp4', status: 'READY', simulation: true, missingDataCodes: [], snapshotVersion: 1, snapshotHash, sourceCompletedAt: '2026-11-30T09:36:00', createdAt: '2026-11-30T09:37:00', frozenAt: '2026-11-30T09:37:00', ...Object.fromEntries(Object.entries(analysis(videoId)).filter(([k]) => !['videoId', 'status', 'attemptId'].includes(k))), evidence: [ { id: '31', frameId: 310, videoTimeSec: 12.4, confidence: .84 }, { id: '32', frameId: 400, videoTimeSec: 16, confidence: .93 }, { id: '33', frameId: 495, videoTimeSec: 19.8, confidence: .85 } ].map(e => ({ ...e, detectionBox: { left: 10, top: 10, right: 100, bottom: 100, imageWidth: 1920, imageHeight: 1080 }, firstDetection: false, maxConfidenceDetection: false, lastDetection: false, firstKeyframeUrl: null, maxKeyframeUrl: null, lastKeyframeUrl: null, videoEvidenceUrl: '' })), location: null, waypoints: [] }

export async function mockApi(page: Page, options: { failList?: boolean; reviewConflict?: boolean } = {}) {
  await page.route('**/media/videos/**', route => route.fulfill({ path: fileURLToPath(new URL('./assets/preview.mp4', import.meta.url)), contentType: 'video/mp4' }))
  let uploaded = false
  let review = { status: 'PENDING_REVIEW', latestReviewId: null as string | null, history: [] as Record<string, unknown>[] }
  let conflict = options.reviewConflict
  const changes = new Map<string, string>()
  const requests: { method: string; url: string; body: unknown }[] = []
  await page.route('**/api/**', async route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname
    requests.push({ method: req.method(), url: req.url(), body: req.headers()['content-type']?.includes('json') ? req.postDataJSON() : req.postData() })
    const ok = async (data: unknown, code = 200) => route.fulfill({ status: code, json: { success: true, message: 'success', data } })
    if (path === '/api/videos/page') {
      if (options.failList) return route.fulfill({ status: 503, json: { success: false, message: '业务服务暂不可用，请重新连接', data: null } })
      const all = uploaded ? [{ ...videos[0]!, id: '3000', title: '新增巡检片段', originalFilename: 'new.mp4' }, ...videos] : videos
      const keyword = url.searchParams.get('keyword') || '', pageNo = Number(url.searchParams.get('page') || 1), pageSize = Number(url.searchParams.get('pageSize') || 8)
      const selected = all.filter(v => v.title.includes(keyword) || v.originalFilename.includes(keyword))
      return ok({ items: selected.slice((pageNo - 1) * pageSize, pageNo * pageSize), total: selected.length, page: pageNo, pageSize })
    }
    if (path === '/api/videos' && req.method() === 'POST') { uploaded = true; return ok({ ...videos[0]!, id: '3000', title: '新增巡检片段', originalFilename: 'new.mp4' }, 201) }
    const match = path.match(/^\/api\/videos\/([^/]+)\/analysis(?:\/(retry))?$/)
    if (match) {
      const id = match[1]!
      if (req.method() === 'POST') { changes.set(id, 'PENDING'); return ok(analysis(id, 'PENDING'), 202) }
      return ok(analysis(id, changes.get(id) || (id === '2001' ? 'FAILED' : id === '3000' ? 'NOT_STARTED' : 'COMPLETED')))
    }
    if (path === '/api/fire-incidents') return ok([incident])
    if (path === `/api/fire-incidents/${caseId}`) return ok(incident)
    if (path.endsWith('/reviews')) {
      if (req.method() === 'POST') {
        if (conflict) { conflict = false; return route.fulfill({ status: 409, json: { success: false, message: '复核版本已更新', data: null } }) }
        const data = req.postDataJSON(); review = { status: data.status, latestReviewId: '4001', history: [{ ...data, id: '4001', caseId, simulation: true, createdAt: '2026-11-30T10:00:00' }] }
        return ok(review, 201)
      }
      return ok(review)
    }
    const run = { id: '6001', caseId, analysisTaskId: incident.analysisTaskId, snapshotVersion: 1, snapshotHash, status: 'PENDING', trace: null, createdAt: '2026-11-30T10:00:00', completedAt: null }
    if (path.endsWith('/agent-runs')) return req.method() === 'POST' ? ok(run, 202) : ok([])
    if (path.endsWith('/agent-runs/6001/stream')) return route.fulfill({ status: 200, contentType: 'text/event-stream', body: `event: run\ndata: ${JSON.stringify({ ...run, status: 'COMPLETED', completedAt: '2026-11-30T10:00:01' })}\n\n` })
    if (path.endsWith('/agent-runs/6001')) return ok({ ...run, status: 'COMPLETED' })
    return route.fulfill({ status: 404, json: { success: false, message: '测试样例未定义该接口', data: null } })
  })
  return requests
}
