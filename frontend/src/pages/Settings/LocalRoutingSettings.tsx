import { useEffect, useState } from "react";
import { getLocalCatalog, saveLocalPolicy, type LocalCatalog } from "../../services/api";

export default function LocalRoutingSettings() {
  const [catalog, setCatalog] = useState<LocalCatalog>();
  const [revision, refresh] = useState(0);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setCatalog(undefined);
    setMessage("Discovering local models…");
    getLocalCatalog(abort.signal).then(data => {
      if (!abort.signal.aborted) { setCatalog(data); setMessage(""); }
    }).catch(() => { if (!abort.signal.aborted) setMessage("Local discovery unavailable."); });
    return () => abort.abort();
  }, [revision]);
  const policy = catalog?.policy;
  const names = Object.keys(catalog?.inventory ?? {});
  const options = names.map(name => <option key={name} value={name} disabled={!catalog?.inventory[name].installed}>{name}{catalog?.inventory[name].installed ? "" : " (not installed)"}</option>);
  return <fieldset className="mt-6 space-y-3 border-t border-white/10 pt-4 text-sm" disabled={saving}>
    <legend className="font-semibold">Local AUTO routing</legend>
    <button type="button" onClick={() => refresh(v => v + 1)}>Refresh catalog</button>
    {catalog && policy && <>
      <div className="grid gap-2 sm:grid-cols-2">{Object.entries(policy.preferences).map(([task, name]) =>
        <label key={task} className="grid gap-1 capitalize">{task.replace(/_/g, " ")}
          <select className="rounded bg-zinc-950 p-2" value={name} onChange={e => setCatalog({...catalog, policy: {...policy, preferences: {...policy.preferences, [task]: e.target.value}}})}>
            <option value="">Unassigned</option>{options}
          </select>
        </label>)}</div>
      <label className="block">Local fallback <select className="rounded bg-zinc-950 p-2" value={policy.fallback}
        onChange={e => setCatalog({...catalog, policy: {...policy, fallback: e.target.value}})}><option value="">None</option>{options}</select></label>
      <label className="block">Maximum model file size (GiB) <input type="number" min={1} max={12} className="w-16 rounded bg-zinc-950 p-2" value={policy.max_model_gib}
        onChange={e => setCatalog({...catalog, policy: {...policy, max_model_gib: Number(e.target.value)}})} /></label>
      <fieldset><legend>Visitor access</legend>{names.map(name => <label key={name} className="block py-1">
        <input type="checkbox" checked={policy.visitor_models.includes(name)} onChange={e => setCatalog({...catalog, policy: {...policy, visitor_models: e.target.checked ? [...policy.visitor_models, name] : policy.visitor_models.filter(n => n !== name)}})} /> {name}
      </label>)}</fieldset>
      <button type="button" className="rounded border border-white/20 px-3 py-2" onClick={async () => {
        setSaving(true);
        try { await saveLocalPolicy(policy); setMessage("Local routing policy saved."); }
        catch { setMessage("Policy was not saved. Check the settings and retry."); }
        finally { setSaving(false); }
      }}>Save routing preferences</button>
    </>}
    <p role="status">{message}</p>
  </fieldset>;
}
