// The first that matches is the one: most browsers also name those they descend from.
const BROWSERS = [
  [/Edg/, 'Edge'],
  [/OPR/, 'Opera'],
  [/Firefox|FxiOS/, 'Firefox'],
  [/Chrome|CriOS/, 'Chrome'],
  [/Safari/, 'Safari'],
] as const
const SYSTEMS = [
  [/Android/, 'Android'],
  [/iPhone/, 'iPhone'],
  [/iPad/, 'iPad'],
  [/Windows/, 'Windows'],
  [/Mac OS/, 'macOS'],
  [/Linux/, 'Linux'],
] as const

const named = (agent: string, names: readonly (readonly [RegExp, string])[]) => names.find(([mark]) => mark.test(agent))?.[1]

/** The browser and the system a user agent stands for, when both are known. */
export function readAgent(agent: string): { browser: string; system: string } | undefined {
  const [browser, system] = [named(agent, BROWSERS), named(agent, SYSTEMS)]
  return browser && system ? { browser, system } : undefined
}
