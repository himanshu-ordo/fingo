const LONGEST = 48
const ORDER =
  /^(?:please\s+)?(?:(?:can|could) you\s+)?(?:i(?:'d| would) like|i (?:want|need)(?: you)?(?: to)?|(?:build|make|create|design)(?: me| us)?)\s+/i

/** A short name for a project, from what the user asked for: "Build me a site for my bakery, with
    a menu" gives "Site for my bakery". */
export function nameFrom(goal: string) {
  let text = goal.trim().replace(/\s+/g, ' ')
  // Twice, for "I want you to build …".
  for (let i = 0; i < 2; i += 1) text = text.replace(ORDER, '')
  text = text.replace(/^(?:an?|the)\s+/i, '').replace(/^[\s.,;:!?]+/, '').split(/[.,;:!?](?:\s|$)|[。、，！？]/)[0]
  if (text.length > LONGEST) {
    const cut = text.slice(0, LONGEST + 1)
    text = cut.slice(0, cut.includes(' ') ? cut.lastIndexOf(' ') : LONGEST)
  }
  return text ? text[0].toLocaleUpperCase() + text.slice(1) : ''
}
