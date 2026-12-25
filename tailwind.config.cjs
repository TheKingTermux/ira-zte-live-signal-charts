/** Tailwind CSS build for the desktop WebView.
 * Scan the Python source because its HTML and UI class names are embedded there.
 */
module.exports = {
  content: ["./router_app.py"],
  safelist: [
    {
      pattern: /^(bg|text|border|ring|from|via|to)-(slate|gray|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|pink|rose)-(50|100|200|300|400|500|600|700|800|900|950)$/
    }
  ],
  theme: { extend: {} },
  plugins: []
};
