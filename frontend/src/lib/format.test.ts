import { describe, expect, it } from "vitest"
import { compactMoney, date, indicator, money, NONE, parseDecimal, parsePercent, percentInput, signedPercent } from "./format"

const clean = (s: string) => s.replace(/\u00a0/g, " ")

describe("entrada de números", () => {
  it.each([
    ["1.234,56", "1234.56"], ["1234,56", "1234.56"], ["1234.56", "1234.56"], ["1.234", "1234"], ["1.234.567", "1234567"],
    ["R$ 10,00", "10.00"], ["0,00012345", "0.00012345"], ["12,", "12"], ["-5", "-5"], ["99999999999999,99", "99999999999999.99"],
  ])("%s vira %s", (a, b) => expect(parseDecimal(a)).toBe(b))
  it.each(["", "abc", "1,2,3", "1.23,4", "12.34.5", "1e5", "NaN"])("recusa %j", (a) => expect(parseDecimal(a)).toBeNull())
  it.each([["7,5", "0.075"], ["100", "1.00"], ["0,03%", "0.0003"], ["-2", "-0.02"], ["12,3456", "0.123456"], ["250", "2.50"]])(
    "%s%% vira %s", (a, b) => expect(parsePercent(a)).toBe(b))
  it("percentual volta igual ao campo", () => expect(percentInput("0.075")).toBe("7,5"))
})

describe("exibição", () => {
  it("dado ausente nunca vira zero", () => {
    for (const f of [money, compactMoney, signedPercent, date]) expect(f(null)).toBe(NONE)
    expect(indicator(null, "%")).toBe(NONE)
    expect(money("0")).not.toBe(NONE)
  })
  it("formata em português", () => {
    expect(clean(money("1234.5"))).toBe("R$ 1.234,50")
    expect(clean(compactMoney(140421000000))).toBe("R$ 140,4 bi")
    expect(signedPercent("0.1234")).toBe("+12,3%")
    expect(date("2026-12-01")).toBe("01/12/2026")
    expect(indicator(3.7357, "x")).toBe("3,74x")
  })
})
