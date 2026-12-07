#!/usr/bin/env node
/**
 * 实时跟踪本地测试服务的日志。
 *
 *   node scripts/logs.js                 全部服务合并输出（每行带服务名前缀）
 *   node scripts/logs.js ai-service      只跟踪 AI 服务
 *   node scripts/logs.js edu-service     只跟踪教育服务（原 edu-data 已合并到这里）
 *   node scripts/logs.js --list          列出可跟踪的服务
 *   node scripts/logs.js --tail 100      先回显最后 100 行（默认 30 行）
 *   node scripts/logs.js --no-follow     只回显最后若干行，然后退出
 *
 * 环境变量 LOGS_DIR 可覆盖日志目录，仅用于测试。
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { StringDecoder } from 'node:string_decoder'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const LOG_DIR = process.env.LOGS_DIR ? path.resolve(process.env.LOGS_DIR) : path.join(ROOT, 'logs')
const POLL_MS = 200
const FLUSH_MS = 1500
const TAIL_CHUNK = 64 * 1024
const SIGNATURE_LEN = 64
const DEFAULT_TAIL = 30

/** 跟踪顺序与 dev.py 的启动顺序一致。 */
const SERVICES = {
  'edu-service': {
    file: 'edu-service.log',
    color: 36,
    desc: '教育业务与数据访问（原 edu-data 已合并）',
  },
  'ai-service': {
    file: 'ai-service.log',
    color: 35,
    desc: '意图识别、工具调用与事实校验',
  },
  'customer-service': {
    file: 'customer-service.log',
    color: 33,
    desc: '会话、人工接管与办理回执',
  },
  student: {
    file: 'student.log',
    color: 32,
    desc: '学员端 Vite 开发服务器',
  },
  staff: {
    file: 'staff.log',
    color: 34,
    desc: '教务客服工作台 Vite 开发服务器',
  },
}
const ORDER = ['edu-service', 'ai-service', 'customer-service', 'student', 'staff']
const ALIASES = { 'edu-data': 'edu-service', edu_data: 'edu-service' }

const colorEnabled = Boolean(process.stdout.isTTY)
const paint = (code, text) => (colorEnabled ? `\u001b[${code}m${text}\u001b[0m` : text)
const dim = (text) => paint(2, text)

/** 去掉日志内容里的 ANSI 转义序列（Vite 会带颜色码写文件，直接显示是乱码）。 */
const ANSI = /\u001b\[[0-9;?]*[ -/]*[@-~]/g
const stripAnsi = (text) => text.replace(ANSI, '')

/**
 * 写 stdout，一律走 process.stdout.write。
 *
 * Windows 下这是关键：TTY 时 Node 用 WriteConsoleW 直接写 UTF-16，
 * 中文按 Unicode 显示，不受控制台代码页（GBK/936）影响；
 * 用 fs.writeSync 直接写原始字节则会按代码页解码，中文变乱码。
 * 重定向到管道或文件时 Node 编码为 UTF-8，退出前会 flush（见 stop 不调 process.exit）。
 */
function out(text) {
  process.stdout.write(text)
}

function fail(message) {
  console.error(message)
  process.exit(1)
}

function usage() {
  out(`用法: node scripts/logs.js [服务名 ...] [选项]

服务名:
  ${ORDER.join(', ')}, all（默认）

选项:
  -n, --tail <行数>   先回显最后若干行，默认 ${DEFAULT_TAIL}
      --no-follow     回显后立即退出，不持续跟踪
  -l, --list          列出可跟踪的服务
  -h, --help          显示本帮助

示例:
  npm run logs                      跟踪全部服务
  npm run ai-service-logs           跟踪 AI 服务
  npm run logs -- edu-service       跟踪教育服务
  npm run logs -- --tail 100        先看最后 100 行再继续跟踪

edu-data 已合并到 edu-service，edu-data 作为别名指向 logs/edu-service.log。
`)
}

function listServices() {
  const width = Math.max(...ORDER.map((name) => name.length))
  out(`日志目录: ${LOG_DIR}\n`)
  for (const name of ORDER) {
    const service = SERVICES[name]
    out(`  ${name.padEnd(width)}  ${service.file.padEnd(22)} ${service.desc}\n`)
  }
}

function parseArgs(argv) {
  const options = { tail: DEFAULT_TAIL, follow: true, names: [], list: false, help: false }
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index]
    if (arg === '--list' || arg === '-l') {
      options.list = true
    } else if (arg === '--help' || arg === '-h') {
      options.help = true
    } else if (arg === '--tail' || arg === '-n') {
      const raw = argv[index + 1]
      const value = Number(raw)
      if (!Number.isInteger(value) || value < 0) {
        fail(`--tail 需要一个非负整数，收到: ${raw === undefined ? '(空)' : raw}`)
      }
      options.tail = value
      index += 1
    } else if (arg === '--no-follow') {
      options.follow = false
    } else if (arg.startsWith('-')) {
      fail(`未知参数: ${arg}（用 --help 查看用法）`)
    } else {
      options.names.push(arg)
    }
  }
  return options
}

function resolveNames(names) {
  if (!names.length) return { targets: [...ORDER], aliases: [] }
  const targets = []
  const aliases = []
  for (const raw of names) {
    const key = raw.toLowerCase()
    if (key === 'all') {
      for (const name of ORDER) if (!targets.includes(name)) targets.push(name)
      continue
    }
    const resolved = ALIASES[key] ?? key
    if (!SERVICES[resolved]) {
      fail(`未知服务: ${raw}。可选: ${ORDER.join(', ')}, all（用 --list 查看说明）`)
    }
    if (resolved !== key) aliases.push({ from: raw, to: resolved })
    if (!targets.includes(resolved)) targets.push(resolved)
  }
  targets.sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b))
  return { targets, aliases }
}

/** 从 position 处读取最多 length 字节，返回实际读到的数据（可能短于 length）。 */
function readAt(file, length, position) {
  const buffer = Buffer.alloc(length)
  const handle = fs.openSync(file, 'r')
  try {
    const bytesRead = fs.readSync(handle, buffer, 0, length, position)
    return buffer.subarray(0, bytesRead)
  } finally {
    fs.closeSync(handle)
  }
}

/** 从文件末尾读取最后 count 行；一次性解码，避免分块切断多字节字符。 */
function readTail(file, count) {
  const handle = fs.openSync(file, 'r')
  try {
    const size = fs.fstatSync(handle).size
    if (count === 0 || size === 0) return { text: '', size }
    const chunks = []
    let start = size
    let lineCount = 0
    // 从末尾向前按块读取，凑够 count+1 个换行就停。
    while (start > 0 && lineCount <= count) {
      const next = Math.max(0, start - TAIL_CHUNK)
      const buffer = Buffer.alloc(start - next)
      const bytesRead = fs.readSync(handle, buffer, 0, buffer.length, next)
      const chunk = buffer.subarray(0, bytesRead)
      chunks.unshift(chunk)
      for (const byte of chunk) if (byte === 0x0a) lineCount += 1
      start = next
    }
    const text = Buffer.concat(chunks).toString('utf8')
    const lines = text.split('\n')
    // 首行可能因从块中间开始而残缺，读到文件头时才是完整的。
    if (start > 0 && lines.length) lines.shift()
    if (lines.length && lines[lines.length - 1] === '') lines.pop()
    const kept = lines.slice(-count)
    return { text: kept.length ? kept.join('\n') + '\n' : '', size }
  } finally {
    fs.closeSync(handle)
  }
}

class Tailer {
  constructor(name, { tail, prefix }) {
    this.name = name
    this.service = SERVICES[name]
    this.file = path.join(LOG_DIR, this.service.file)
    this.tail = tail
    this.prefix = prefix ? `${paint(`1;${this.service.color}`, name.padEnd(16))} │ ` : ''
    this.decoder = new StringDecoder('utf8')
    this.partial = ''
    this.offset = 0
    this.signature = Buffer.alloc(0)
    this.missing = false
    this.lastDataAt = Date.now()
  }

  line(text) {
    out(this.prefix + stripAnsi(text) + '\n')
  }

  note(text) {
    out(this.prefix + dim(text) + '\n')
  }

  reportMissing() {
    if (this.missing) return
    this.missing = true
    this.note(`等待 ${this.file} 出现（先在另一个窗口执行 npm run dev）`)
  }

  prime() {
    try {
      fs.statSync(this.file)
    } catch {
      this.reportMissing()
      return
    }
    this.missing = false
    const { text, size: readSize } = readTail(this.file, this.tail)
    this.offset = readSize
    this.lastDataAt = Date.now()
    this.rememberSignature()
    if (!text) return
    const lines = text.split('\n')
    if (lines[lines.length - 1] === '') lines.pop()
    for (const line of lines) this.line(line.replace(/\r$/, ''))
  }

  /** 记录 offset 之前最后若干字节，用于识别文件是否被整体重写。 */
  rememberSignature() {
    const length = Math.min(SIGNATURE_LEN, this.offset)
    this.signature = length === 0 ? Buffer.alloc(0) : readAt(this.file, length, this.offset - length)
  }

  /** 已读位置之前的字节是否仍与上次一致；不一致说明文件被截断或重写。 */
  signatureIntact() {
    if (this.signature.length === 0) return true
    if (this.offset < this.signature.length) return false
    const current = readAt(this.file, this.signature.length, this.offset - this.signature.length)
    return current.equals(this.signature)
  }

  reset(reason) {
    this.offset = 0
    this.decoder = new StringDecoder('utf8')
    this.partial = ''
    this.signature = Buffer.alloc(0)
    this.note(reason)
  }

  poll() {
    let size
    try {
      size = fs.statSync(this.file).size
    } catch {
      this.reportMissing()
      return
    }
    if (this.missing) {
      this.missing = false
      this.reset('日志文件已出现，从头开始跟踪')
    }
    // dev.py 每次启动都用 "w" 重建日志文件。只比大小不可靠：新内容更长时
    // 会像追加一样漏掉开头，所以再比对已读位置的尾部字节。
    if (size < this.offset || !this.signatureIntact()) {
      this.reset('日志文件被重建（服务重启），从头继续跟踪')
    }
    if (size > this.offset) {
      const length = size - this.offset
      const buffer = readAt(this.file, length, this.offset)
      if (buffer.length === 0) return
      this.offset += buffer.length
      this.lastDataAt = Date.now()
      this.consume(this.partial + this.decoder.write(buffer))
      this.rememberSignature()
    }
    // 最后一行可能还没有换行符，静默一段时间后补发，避免一直不显示。
    if (this.partial && Date.now() - this.lastDataAt > FLUSH_MS) {
      const line = this.partial
      this.partial = ''
      this.line(line.replace(/\r$/, ''))
    }
  }

  consume(text) {
    const lines = text.split('\n')
    this.partial = lines.pop() ?? ''
    for (const line of lines) this.line(line.replace(/\r$/, ''))
  }
}

function main() {
  const options = parseArgs(process.argv.slice(2))
  if (options.help) return usage()
  if (options.list) return listServices()

  const { targets, aliases } = resolveNames(options.names)
  for (const alias of aliases) {
    out(dim(`${alias.from} 已合并到 ${alias.to}，改为跟踪 logs/${SERVICES[alias.to].file}`) + '\n')
  }

  out(`跟踪日志: ${targets.join(', ')}${options.follow ? '（Ctrl+C 退出）' : ''}\n`)
  out(dim(`目录: ${LOG_DIR}`) + '\n')

  const tailers = targets.map(
    (name) => new Tailer(name, { tail: options.tail, prefix: targets.length > 1 }),
  )
  for (const tailer of tailers) tailer.prime()
  if (!options.follow) return

  const timer = setInterval(() => {
    for (const tailer of tailers) {
      try {
        tailer.poll()
      } catch (error) {
        tailer.note(`读取失败: ${error.message}`)
      }
    }
  }, POLL_MS)

  let stopped = false
  const stop = () => {
    if (stopped) return
    stopped = true
    // 只清定时器：按 Ctrl+C 后终端会自然回到提示符，不再打印退出提示。
    clearInterval(timer)
  }
  process.on('SIGINT', stop)
  process.on('SIGTERM', stop)
}

main()
