import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'

const dist = path.resolve('dist')
const output = path.join(dist, 'exported-pages')
const pages = {
  'index.html': ['home', 'Home'],
  'student-auth.html': ['student-auth', 'Student sign in'],
  'professor-auth.html': ['professor-auth', 'Professor sign in'],
  'register.html': ['register', 'Student registration'],
  'professor-register.html': ['professor-register', 'Professor registration'],
  'professor.html': ['faculty', 'Professor dashboard'],
  'student.html': ['student', 'Student dashboard'],
  'attendance-history.html': ['history', 'Attendance history'],
  'change-password.html': ['password', 'Change password'],
  'wifi-blocked.html': ['wifi', 'Wi-Fi blocked'],
}

const html = await readFile(path.join(dist, 'index.html'), 'utf8')
const scriptPath = html.match(/<script type="module"[^>]*src="(\/assets\/[^"]+)"[^>]*><\/script>/)?.[1]
const cssPath = html.match(/<link rel="stylesheet"[^>]*href="(\/assets\/[^"]+)"[^>]*>/)?.[1]
if (!scriptPath || !cssPath) throw new Error('Could not find the built JavaScript and CSS assets')

const [script, css] = await Promise.all([
  readFile(path.join(dist, scriptPath.slice(1)), 'utf8'),
  readFile(path.join(dist, cssPath.slice(1)), 'utf8'),
])

await mkdir(output, { recursive: true })
for (const [filename, [page, title]] of Object.entries(pages)) {
  const standalone = html
    .replace(/<script type="module"[^>]*src="\/assets\/[^"]+"[^>]*><\/script>/, () => `<script type="module">${script.replaceAll('</script', '<\\/script')}</script>`)
    .replace(/<link rel="stylesheet"[^>]*href="\/assets\/[^"]+"[^>]*>/, () => `<style>${css.replaceAll('</style', '<\\/style')}</style>`)
    .replace('<div id="root"></div>', `<div id="root" data-page="${page}"></div>`)
    .replace(/<title>[^<]*<\/title>/, `<title>${title} | MANIT Smart Attendance</title>`)
  await writeFile(path.join(output, filename), standalone)
}

console.log(`Exported ${Object.keys(pages).length} standalone HTML pages to ${output}`)
