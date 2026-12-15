const required = ['chromium', 'firefox', 'webkit']
const coverageTags = ['@desktop', '@responsive']

class BrowserCoverage {
  onBegin(_config, suite) {
    this.suite = suite
  }

  onEnd({ status }) {
    if (status !== 'passed') return

    const projects = this.suite.suites
    const missing = []
    for (const engine of required) {
      const project = projects.find(suite => suite.project()?.name === engine)
      if (project?.project()?.use.browserName !== engine) {
        missing.push(`${engine}: missing project or browser mismatch`)
        continue
      }

      const passing = project.allTests().filter(test =>
        test.expectedStatus === 'passed' && test.results.some(result => result.status === 'passed'),
      )
      for (const tag of coverageTags) {
        if (!passing.some(test => test.tags.includes(tag))) missing.push(`${engine}: ${tag}`)
      }
    }

    if (missing.length) {
      console.error(`Missing passing Playwright coverage:\n  ${missing.join('\n  ')}`)
      return { status: 'failed' }
    }
  }
}

module.exports = BrowserCoverage
