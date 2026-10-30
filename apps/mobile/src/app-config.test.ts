const appConfig = require('../app.config.js') as (options: { config: object }) => object

const originalNodeEnv = process.env.NODE_ENV
const originalApi = process.env.EXPO_PUBLIC_PA_SAKHA_API
const originalArgv = process.argv

afterEach(() => {
  if (originalNodeEnv === undefined) Reflect.deleteProperty(process.env, 'NODE_ENV')
  else process.env.NODE_ENV = originalNodeEnv
  if (originalApi === undefined) delete process.env.EXPO_PUBLIC_PA_SAKHA_API
  else process.env.EXPO_PUBLIC_PA_SAKHA_API = originalApi
  process.argv = originalArgv
})

const release = () => {
  process.argv = [...originalArgv, 'export:embed', '--platform', 'android', '--dev', 'false']
}

test.each([undefined, '', 'http://127.0.0.1:8000', 'https://'])(
  'release bundle rejects API URL %s',
  (url) => {
    release()
    if (url === undefined) delete process.env.EXPO_PUBLIC_PA_SAKHA_API
    else process.env.EXPO_PUBLIC_PA_SAKHA_API = url
    expect(() => appConfig({ config: {} })).toThrow('EXPO_PUBLIC_PA_SAKHA_API')
  },
)

test('release bundle accepts an HTTPS API URL', () => {
  release()
  process.env.EXPO_PUBLIC_PA_SAKHA_API = 'https://example.test'
  const config = { name: 'Sakha' }
  expect(appConfig({ config })).toBe(config)
})

test('a production export without an API URL is not a release bundle', () => {
  process.env.NODE_ENV = 'production'
  delete process.env.EXPO_PUBLIC_PA_SAKHA_API
  process.argv = [...originalArgv, 'export', '--platform', 'android']
  expect(appConfig({ config: {} })).toEqual({})
})

test.each([undefined, 'http://127.0.0.1:8000'])('debug config accepts API URL %s', (url) => {
  process.env.NODE_ENV = 'development'
  if (url === undefined) delete process.env.EXPO_PUBLIC_PA_SAKHA_API
  else process.env.EXPO_PUBLIC_PA_SAKHA_API = url
  expect(appConfig({ config: {} })).toEqual({})
})
