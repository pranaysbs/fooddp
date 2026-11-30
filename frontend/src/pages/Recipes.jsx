import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, parseApiError } from '../api/api';
import { AlertCircle, Plus, X } from 'lucide-react';
import useLocations, { LocationPicker, NoLocations } from '../hooks/useLocations';
import StarterMenuPicker from '../components/StarterMenuPicker';
import { getMarket, marketInfo, money } from '../utils/market';
import { TierBadge } from '../components/ui';

// Indian kitchens measure in grams, kilograms, millilitres and litres; US kitchens in ounces and pounds.
const unitsFor = () => (getMarket() === 'IN'
  ? ['g', 'kg', 'ml', 'l', 'each', 'tsp', 'tbsp', 'cup', 'oz', 'lb', 'fl oz', 'qt', 'gal']
  : ['oz', 'lb', 'fl oz', 'cup', 'tbsp', 'tsp', 'qt', 'gal', 'each', 'g', 'kg', 'ml', 'l']);
const inp = 'border border-slate-200 rounded-lg px-2 py-2 text-sm focus:outline-none focus:border-orange-400';

// Items that substitute for each other share a group; a promo on one lowers the forecast for the others.
function GroupEditor({ item, groups, onSaved }) {
  const [value, setValue] = useState(item.substitution_group || '');
  const [state, setState] = useState('');
  const dirty = (value.trim() || null) !== (item.substitution_group || null);
  const save = async () => {
    setState('saving');
    try {
      const res = await api.put(`/menu/items/${item.id}`, { substitution_group: value.trim() });
      setValue(res.data.substitution_group || '');
      setState('saved');
      onSaved(res.data);
    } catch (e) {
      setState(parseApiError(e, 'Save failed'));
    }
  };
  const listId = `groups-${item.id}`;
  return (
    <div className="flex items-center gap-1.5">
      <label htmlFor={`grp-${item.id}`} className="text-xs font-semibold text-slate-500"
        title="Items in the same group compete for the same guests, e.g. all burgers. A promo on one lowers the forecast for the others.">
        Substitution group
      </label>
      <input id={`grp-${item.id}`} list={listId} value={value} placeholder="e.g. burgers" maxLength={60}
        onChange={(e) => { setValue(e.target.value); setState(''); }}
        onKeyDown={(e) => { if (e.key === 'Enter' && dirty) save(); }}
        className={`${inp} w-36 py-1`} />
      <datalist id={listId}>{groups.map((g) => <option key={g} value={g} />)}</datalist>
      {dirty && <button onClick={save} className="text-xs font-bold text-orange-600 hover:underline">{state === 'saving' ? '…' : 'Save'}</button>}
      {!dirty && state === 'saved' && <span className="text-xs text-green-600">Saved</span>}
      {state && !['saving', 'saved'].includes(state) && <span className="text-xs text-red-600">{state}</span>}
    </div>
  );
}

function RecipeEditor({ item, ingredients, onSaved, tier, groups, onItemSaved }) {
  const UNITS = unitsFor();
  const [lines, setLines] = useState(() => item.recipes.map((r) => ({
    ingredient_id: r.ingredient_id || ingredients.find((i) => i.name.toLowerCase() === r.ingredient_name.toLowerCase())?.id || '',
    quantity: r.quantity, unit: r.unit, yield_pct: r.yield_pct ?? 100, waste_allowance_pct: r.waste_allowance_pct ?? 0,
  })));
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState('');

  const update = (i, k, v) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, [k]: v } : l)));

  const save = async () => {
    setSaving(true);
    setMsg('');
    try {
      const payload = lines.filter((l) => l.ingredient_id && l.quantity !== '').map((l) => {
        const ing = ingredients.find((i) => i.id === Number(l.ingredient_id));
        return {
          ingredient_id: Number(l.ingredient_id), ingredient_name: ing?.name || '',
          quantity: Number(l.quantity), unit: l.unit,
          yield_pct: Number(l.yield_pct) || 100, waste_allowance_pct: Number(l.waste_allowance_pct) || 0,
        };
      });
      await api.put(`/menu/items/${item.id}/recipes`, payload);
      setMsg('Saved');
      onSaved();
    } catch (e) {
      setMsg(parseApiError(e, 'Save failed'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-black text-slate-900">{item.dish_name}</h3>
            {tier && <TierBadge tier={tier.tier} />}
            {tier?.volume_28d > 0 && <span className="text-[11px] text-slate-400">{Math.round(tier.volume_28d)} sold in 28 days</span>}
          </div>
          <p className="text-xs text-slate-500">{item.category || 'uncategorized'} · {item.selling_price == null ? 'no price' : money(item.selling_price, 2)} · per serving</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <GroupEditor item={item} groups={groups} onSaved={onItemSaved} />
          {lines.length === 0 && <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-700">No recipe</span>}
        </div>
      </div>

      {lines.length > 0 && (
        <div className="hidden sm:grid grid-cols-12 gap-2 text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1">
          <span className="col-span-4">Ingredient</span><span className="col-span-2">Qty</span><span className="col-span-2">Unit</span>
          <span className="col-span-2" title="Usable share after trimming or cooking">Yield %</span><span className="col-span-1" title="Extra prep loss">Loss %</span>
        </div>
      )}
      <div className="space-y-2">
        {lines.map((l, i) => (
          <div key={i} className="grid grid-cols-12 gap-2 items-center">
            <select aria-label="Ingredient" value={l.ingredient_id} onChange={(e) => update(i, 'ingredient_id', e.target.value)} className={`${inp} col-span-12 sm:col-span-4`}>
              <option value="">Choose…</option>
              {ingredients.map((g) => <option key={g.id} value={g.id}>{g.name} ({g.unit})</option>)}
            </select>
            <input aria-label="Quantity per serving" type="number" min="0" step="any" value={l.quantity} onChange={(e) => update(i, 'quantity', e.target.value)} className={`${inp} col-span-3 sm:col-span-2`} />
            <select aria-label="Unit" value={l.unit} onChange={(e) => update(i, 'unit', e.target.value)} className={`${inp} col-span-3 sm:col-span-2`}>
              {UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
            <input aria-label="Yield percent" type="number" min="1" max="100" value={l.yield_pct} onChange={(e) => update(i, 'yield_pct', e.target.value)} className={`${inp} col-span-2 sm:col-span-2`} />
            <input aria-label="Prep loss percent" type="number" min="0" max="100" value={l.waste_allowance_pct} onChange={(e) => update(i, 'waste_allowance_pct', e.target.value)} className={`${inp} col-span-2 sm:col-span-1`} />
            <button aria-label="Remove line" onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))} className="col-span-2 sm:col-span-1 text-slate-400 hover:text-red-600 flex justify-center">
              <X className="w-4 h-4" />
            </button>
          </div>
        ))}
      </div>

      <div className="mt-3 flex items-center gap-3">
        <button onClick={() => setLines((ls) => [...ls, { ingredient_id: '', quantity: '', unit: UNITS[0], yield_pct: 100, waste_allowance_pct: 0 }])}
          className="flex items-center gap-1 text-sm font-semibold text-orange-600 hover:text-orange-700">
          <Plus className="w-4 h-4" /> Add ingredient
        </button>
        <button onClick={save} disabled={saving} className="ml-auto bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-bold px-4 py-2 rounded-xl text-sm">
          {saving ? 'Saving…' : 'Save recipe'}
        </button>
        {msg && <span className={`text-sm ${msg === 'Saved' ? 'text-green-600' : 'text-red-600'}`}>{msg}</span>}
      </div>
    </div>
  );
}

function IngredientRow({ ing, onSaved }) {
  const [f, setF] = useState({
    pack_size: ing.pack_size ?? '', min_order_qty: ing.min_order_qty ?? '', lead_time_days: ing.lead_time_days ?? '',
    unit_cost: ing.unit_cost ?? '', supplier: ing.supplier ?? '',
  });
  const [state, setState] = useState('');
  const save = async () => {
    setState('saving');
    const n = (v) => (v === '' || v === null ? null : Number(v));
    try {
      await api.put(`/menu/ingredients/${ing.id}`, {
        name: ing.name, unit: ing.unit, sku: ing.sku, shelf_life_days: ing.shelf_life_days, storage: ing.storage,
        unit_cost: Number(f.unit_cost) || 0, supplier: f.supplier || null,
        pack_size: n(f.pack_size), min_order_qty: n(f.min_order_qty), lead_time_days: n(f.lead_time_days),
      });
      setState('saved');
      onSaved();
    } catch (e) {
      setState(parseApiError(e, 'Save failed'));
    }
  };
  const field = (k, label, w = 'w-20') => (
    <input aria-label={`${label} for ${ing.name}`} value={f[k]} onChange={(e) => setF((p) => ({ ...p, [k]: e.target.value }))}
      className={`${inp} ${w}`} type={k === 'supplier' ? 'text' : 'number'} min="0" step="any" />
  );
  return (
    <tr className="border-b border-slate-50">
      <td className="py-2 pr-2 font-semibold text-slate-800">{ing.name}<span className="text-xs text-slate-400 ml-1">({ing.unit})</span></td>
      <td className="py-2 pr-2">{field('unit_cost', 'Cost per unit')}</td>
      <td className="py-2 pr-2">{field('pack_size', 'Pack size')}</td>
      <td className="py-2 pr-2">{field('min_order_qty', 'Minimum order')}</td>
      <td className="py-2 pr-2">{field('lead_time_days', 'Lead time days', 'w-16')}</td>
      <td className="py-2 pr-2">{field('supplier', 'Supplier', 'w-32')}</td>
      <td className="py-2">
        <button onClick={save} className="text-sm font-bold text-orange-600 hover:underline">{state === 'saving' ? '…' : state === 'saved' ? 'Saved' : 'Save'}</button>
        {state && !['saving', 'saved'].includes(state) && <p className="text-xs text-red-600">{state}</p>}
      </td>
    </tr>
  );
}

export default function Recipes() {
  const { locations, locationId, setLocationId, loading: locLoading } = useLocations();
  const [tab, setTab] = useState('recipes');
  const [items, setItems] = useState([]);
  const [ingredients, setIngredients] = useState([]);
  const [error, setError] = useState('');
  const [version, setVersion] = useState(0);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [notice, setNotice] = useState('');
  const [tiers, setTiers] = useState({});
  const hasStarterMenu = getMarket() === 'IN';

  const load = useCallback(async () => {
    if (!locationId) return;
    try {
      const [m, i] = await Promise.all([api.get(`/menu/location/${locationId}/items`), api.get('/menu/ingredients')]);
      setItems(m.data);
      setIngredients(i.data);
    } catch (e) {
      setError(parseApiError(e, 'Could not load menu'));
    }
    // Tiers are a nice-to-have here; the recipe editor works without them
    api.get(`/forecast/velocity-tiers?location_id=${locationId}`)
      .then((r) => setTiers(Object.fromEntries(r.data.items.map((t) => [t.menu_item_name.trim().toLowerCase(), t]))))
      .catch(() => setTiers({}));
  }, [locationId]);

  // Group edits update the item in place so recipe edits in progress are kept
  const onItemSaved = (updated) => setItems((xs) => xs.map((x) => (x.id === updated.id ? { ...x, ...updated, recipes: x.recipes } : x)));
  const groups = [...new Set(items.map((i) => i.substitution_group).filter(Boolean))].sort();

  useEffect(() => { load(); }, [load, version]);

  if (!locLoading && locations.length === 0) return <div className="max-w-4xl mx-auto py-4 px-4"><NoLocations /></div>;

  const missing = items.filter((i) => !i.recipes?.length).length;

  return (
    <div className="max-w-4xl mx-auto space-y-5 py-4 px-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Recipes & ingredients</h1>
          <p className="text-slate-500 text-sm">Recipes turn forecast servings into ingredient amounts for prep and purchasing.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {hasStarterMenu && (
            <button onClick={() => setPickerOpen((o) => !o)}
              className="border border-orange-300 text-orange-700 hover:bg-orange-50 font-bold px-4 py-2 rounded-xl text-sm">
              {pickerOpen ? 'Hide dish list' : 'Add Indian dishes'}
            </button>
          )}
          <LocationPicker locations={locations} locationId={locationId} setLocationId={setLocationId} />
        </div>
      </div>

      {notice && <div role="status" className="p-3 bg-green-50 border border-green-200 rounded-xl text-sm text-green-800">{notice}</div>}
      {hasStarterMenu && (pickerOpen || (items.length === 0 && !error)) && (
        <StarterMenuPicker locationId={locationId} onClose={pickerOpen ? () => setPickerOpen(false) : undefined}
          onAdded={(r) => { setNotice(r.message); setPickerOpen(false); setVersion((v) => v + 1); }} />
      )}

      <div className="flex gap-2" role="tablist">
        {[['recipes', `Recipes${missing ? ` (${missing} missing)` : ''}`], ['ingredients', 'Ingredient purchasing']].map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`px-4 py-2 rounded-xl text-sm font-bold border ${tab === k ? 'bg-slate-900 text-white border-slate-900' : 'border-slate-200 text-slate-600'}`}>
            {label}
          </button>
        ))}
      </div>

      {error && <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700"><AlertCircle className="w-4 h-4" /> {error}</div>}

      {tab === 'recipes' && (
        items.length === 0 ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-600">
            No menu items for this location yet. Add them on the <Link to="/dashboard" className="text-orange-600 font-semibold underline">dashboard</Link> or <Link to="/import" className="text-orange-600 font-semibold underline">import your menu</Link>.
          </div>
        ) : ingredients.length === 0 ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-600">
            Add ingredients first (dashboard or <Link to="/import" className="text-orange-600 font-semibold underline">inventory import</Link>), then link them to menu items here.
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-slate-500">
              Badges show each item's sales tier over the last 28 days: <strong>Top 20% Hero</strong> items are forecast at the 75th percentile so they run out less often.
              Put items that compete for the same guests (all burgers, all biryanis) in one substitution group so a promo on one lowers the forecast for the others.
            </p>
            {items.map((it) => (
              <RecipeEditor key={`${it.id}-${version}`} item={it} ingredients={ingredients} onSaved={() => setVersion((v) => v + 1)}
                tier={tiers[it.dish_name.trim().toLowerCase()]} groups={groups} onItemSaved={onItemSaved} />
            ))}
          </div>
        )
      )}

      {tab === 'ingredients' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-4 overflow-x-auto">
          <p className="text-xs text-slate-500 mb-3">Pack size and minimum order are in each ingredient's own unit. Purchasing rounds orders up to whole packs.</p>
          <table className="w-full text-sm">
            <thead><tr className="text-xs font-bold text-slate-500 uppercase tracking-wider border-b border-slate-100 text-left">
              <th className="pb-2">Ingredient</th><th className="pb-2">{marketInfo().symbol} / unit</th><th className="pb-2">Pack size</th>
              <th className="pb-2">Min order</th><th className="pb-2">Lead days</th><th className="pb-2">Supplier</th><th />
            </tr></thead>
            <tbody>{ingredients.map((g) => <IngredientRow key={g.id} ing={g} onSaved={load} />)}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
