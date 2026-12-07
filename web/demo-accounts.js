import { createHmac } from 'node:crypto'

// Only the local demo launcher supplies this per-run key to its own service processes.
export function demoAccounts(portal, key) {
  const staff = portal === 'staff'
  // 客服入口同时提供接待客服与管理员两个演示身份，管理员账号以 edu-admin- 前缀区分。
  const accounts = staff ? ['edu-staff-01', 'edu-admin-01'] : ['386', '573', '366']
  const roleOf = id => {
    if (!staff) return 'user'
    return id.startsWith('edu-admin-') ? 'admin' : 'staff'
  }
  function install(server) {
    server.middlewares.use((req, res, next) => {
      if (req.url?.split('?')[0] !== '/api/v1/portal/session') return next()
      res.setHeader('Cache-Control', 'no-store')
      res.setHeader('Content-Type', 'application/json')
      const host = req.headers.host || ''
      const local = ['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(req.socket.remoteAddress)
      if (!local || !/^(127\.0\.0\.1|localhost)(:\d+)?$/.test(host) ||
          req.method !== 'POST' || req.headers.origin !== 'http://' + host) {
        res.statusCode = 403
        return res.end('{}')
      }
      if (!key) {
        res.statusCode = 503
        return res.end(JSON.stringify({detail:'请在 web 目录运行 npm.cmd run dev 启动测试环境。'}))
      }
      const id = req.headers['x-demo-account'] || accounts[0]
      if (!accounts.includes(id)) { res.statusCode = 403; return res.end('{}') }
      const role = roleOf(id)
      const iat = Math.floor(Date.now() / 1000)
      const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url')
      // aud/iss/iat/exp 四项是服务端强制校验的，缺任何一项都会被拒。
      const payload = encode({alg:'HS256',typ:'JWT'}) + '.' + encode({
        user_id:id, sub:id, role, aud:'user-portal', iss:'local-demo', iat, exp:iat+28800
      })
      const signature = createHmac('sha256', key).update(payload).digest('base64url')
      res.end(JSON.stringify({token:payload+'.'+signature,role,id,accounts,expiresAt:(iat+28800)*1000}))
    })
  }
  return { name:'local-demo-session', configureServer:install, configurePreviewServer:install }
}
