// Each job runs in a disposable worker with a bounded wait per frame.
// The host exposes only scene inputs and the encoded frame buffer.
const job = {};
function startRenderer(source) {
  const responder = [
    "self.onmessage = async event => {",
    "  try {",
    "    const {action, args} = event.data;",
    "    if (action === 'init') { await initialize(args); self.postMessage({ready:true}); }",
    "    else { const data = await renderFrame(...args); self.postMessage({data}, [data]); }",
    "  } catch (error) { self.postMessage({error: String(error.stack || error)}); }",
    "};"
  ].join("\n");
  const url = URL.createObjectURL(new Blob([source, "\n", responder], {type: "text/javascript"}));
  job.worker = new Worker(url);
  URL.revokeObjectURL(url);
}

async function runRenderer(message) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      job.worker.terminate();
      reject(Error("Drawing took over 15 seconds. Check the scene program for a loop."));
    }, 15000);
    job.worker.onerror = event => {
      clearTimeout(timer);
      reject(Error(event.message + " at line " + event.lineno));
    };
    job.worker.onmessage = event => {
      clearTimeout(timer);
      if (event.data.error) return reject(Error(event.data.error));
      if (event.data.ready) return resolve(true);
      const reader = new FileReader();
      reader.onerror = () => reject(reader.error);
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.readAsDataURL(new Blob([event.data.data]));
    };
    job.worker.postMessage(message);
  });
}
