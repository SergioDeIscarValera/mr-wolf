/** Where whoever shows the settings hears that they changed, and nobody else is drawn again for it. */
export const told = new EventTarget()

export const tell = () => told.dispatchEvent(new Event('change'))
