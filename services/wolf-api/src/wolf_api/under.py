"""What is under the pointer of a viewer on a page: the shape it gives the pointer, and a list,
which its browser would open in a window that is in no picture. It is shown to the viewer
instead, and picked from for them."""

import asyncio
from typing import Any

from wolf_api.cdp import Cdp
from wolf_contracts.api import BrowserList

# How long a page may take to say what is there. A busy one is pressed all the same.
SAYS_WITHIN = 0.25
# The innermost element at a place that goes from 0 to 1 across the page, into its frames too
# unless they are of another site.
UNDER = """((x, y) => {
  let [root, under] = [document, null]
  while (root) {
    const next = root.elementFromPoint(x, y)
    if (!next || next === under) break
    under = next
    root = under.shadowRoot
    if (!root && under.contentDocument) {
      const box = under.getBoundingClientRect()
      x -= box.left + under.clientLeft
      y -= box.top + under.clientTop
      root = under.contentDocument
    }
  }
  return under
})(%f * innerWidth, %f * innerHeight)"""
# The last of the shapes a page names is one any browser has.
CURSOR = "getComputedStyle(%s ?? document.documentElement).cursor.split(',').pop().trim()"
LIST = """(() => {
  const list = %s?.closest('select')
  return list && !list.disabled && !list.multiple && list.size < 2 ? list : null
})()"""
SAYS = """function () {
  let { left, top, width, height } = this.getBoundingClientRect()
  let view = this.ownerDocument.defaultView
  for (; view.frameElement; view = view.parent) {
    const box = view.frameElement.getBoundingClientRect()
    left += box.left + view.frameElement.clientLeft
    top += box.top + view.frameElement.clientTop
  }
  this.focus()
  return {
    x: left / view.innerWidth,
    y: top / view.innerHeight,
    width: width / view.innerWidth,
    height: height / view.innerHeight,
    chosen: this.selectedIndex,
    options: [...this.options].map(({ label, disabled, parentElement: group }) => (
      { label, group: group.label ?? '', disabled: disabled || Boolean(group.disabled) }
    )),
  }
}"""
PICK = """function (option) {
  if (this.selectedIndex === option) return
  this.selectedIndex = option
  for (const kind of ['input', 'change']) {
    this.dispatchEvent(new Event(kind, { bubbles: true, composed: true }))
  }
}"""


async def _ask(page: Cdp, method: str, **params: Any) -> dict[str, Any]:
    answer = await asyncio.wait_for(page.call(method, **params), SAYS_WITHIN)
    result: dict[str, Any] = answer["result"]
    return result


async def cursor(page: Cdp, x: float, y: float) -> str:
    found = await _ask(page, "Runtime.evaluate", expression=CURSOR % (UNDER % (x, y)))
    return str(found.get("value", ""))


async def find(page: Cdp, x: float, y: float) -> tuple[str, BrowserList] | None:
    """The list at a place of the page, if there is one: its name to `pick` from it, and what
    it offers."""
    found = await _ask(page, "Runtime.evaluate", expression=LIST % (UNDER % (x, y)))
    if (name := found.get("objectId")) is None:
        return None
    said = await _ask(
        page, "Runtime.callFunctionOn", objectId=name, functionDeclaration=SAYS, returnByValue=True
    )
    return name, BrowserList.model_validate(said["value"])


async def pick(page: Cdp, name: str, option: int) -> None:
    """Picks as a person does: the page is told it changed."""
    how = {"functionDeclaration": PICK, "arguments": [{"value": option}], "userGesture": True}
    await page.post("Runtime.callFunctionOn", objectId=name, **how)
