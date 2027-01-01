const fs = require("node:fs"), path = require("node:path");
const { loadPyodide } = require(path.resolve(process.argv[2], "pyodide.js"));

(async () => {
  if (!process.argv[3]) throw Error("Usage: node tests/native-regressions.cjs <pyodide directory> <mod-merged campaign-files.json>");
  const py = await loadPyodide({ indexURL: path.resolve(process.argv[2]) });
  const files = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
  const src = path.join(__dirname, "../code/python");
  for (const name of fs.readdirSync(src).filter(name => name.endsWith(".py"))) {
    files["mods/m_powered_runs/" + name] = fs.readFileSync(path.join(src, name), "utf8");
  }
  for (const [name, value] of Object.entries(files)) {
    if (typeof value !== "string") continue;
    const target = "/game/" + name;
    py.FS.mkdirTree(path.posix.dirname(target));
    py.FS.writeFile(target, value);
  }
  await py.runPythonAsync(fs.readFileSync(path.join(__dirname, "native_regressions.py"), "utf8"));
})().catch(error => { console.error(error); process.exitCode = 1; });
