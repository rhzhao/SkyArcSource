import bytes from './solver.generated.js'
// A synchronous local module under 55 KiB. Each simulation has separate state.
// No fetch, workers or network permission required, including on file URLs.
const library=new WebAssembly.Module(Uint8Array.from(atob(bytes),c=>c.charCodeAt(0)))
export function solver(terrain){
  const wasi_snapshot_preview1={
    random_get(ptr,len){
      crypto.getRandomValues(new Uint8Array(api.memory.buffer,ptr,len))
      return 0
    }
  }
  const api=new WebAssembly.Instance(library,{env:{terrain},wasi_snapshot_preview1}).exports
  api._initialize()
  return {api,state:new Float32Array(api.memory.buffer,api.snapshot(),api.snapshotSize())}
}
