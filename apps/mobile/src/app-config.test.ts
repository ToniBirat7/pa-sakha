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

test.each([undefined, '', 'http://127.0.0.1:8000', 'https://'])(
  'release config rejects API URL %s',
  (url) => {
    process.env.NODE_ENV = 'production'
    if (url === undefined) delete process.env.EXPO_PUBLIC_PA_SAKHA_API
    else process.env.EXPO_PUBLIC_PA_SAKHA_API = url
    expect(() => appConfig({ config: {} })).toThrow('EXPO_PUBLIC_PA_SAKHA_API')
  },
)

test('release config accepts an HTTPS API URL', () => {
  process.env.NODE_ENV = 'production'
  process.env.EXPO_PUBLIC_PA_SAKHA_API = 'https://example.test'
  const config = { name: 'Sakha' }
  expect(appConfig({ config })).toBe(config)
})

test('release bundle rejects HTTP even if NODE_ENV is development', () => {
  process.env.NODE_ENV = 'development'
  process.env.EXPO_PUBLIC_PA_SAKHA_API = 'http://127.0.0.1:8000'
  process.argv = [...originalArgv, 'export:embed', '--dev', 'false']
  expect(() => appConfig({ config: {} })).toThrow('EXPO_PUBLIC_PA_SAKHA_API')
})

test.each([undefined, 'http://127.0.0.1:8000'])('debug config accepts API URL %s', (url) => {
  process.env.NODE_ENV = 'development'
  if (url === undefined) delete process.env.EXPO_PUBLIC_PA_SAKHA_API
  else process.env.EXPO_PUBLIC_PA_SAKHA_API = url
  expect(appConfig({ config: {} })).toEqual({})
})
