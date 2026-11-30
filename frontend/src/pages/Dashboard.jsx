import React, { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import StatCard from '../components/StatCard';
import WasteChart from '../components/WasteChart';
import DemandTrendChart from '../components/DemandTrendChart';
import SubscriptionCard from '../components/SubscriptionCard';
import {
  getDashboardStats, getMealHistory, getUpcomingPredictions,
  getSubscriptionStatus, getTopMenuItems,
  getMenus, addMenuItem, getIngredients, createIngredient,
} from '../api/api';
import {
  CATEGORY_META,
} from '../data/usaMenuData';
import { catalog } from '../data/catalog';
import { formatWeight, marketInfo, money, weightUnit } from '../utils/market';
import { Plus, X, Search, ChevronDown, ChevronUp, Loader2, AlertCircle, BookOpen, ShoppingBasket } from 'lucide-react';
import QuickTipsBar from '../components/QuickTipsBar';

const MEAL_ICONS = { breakfast: '🥞', lunch: '🌞', dinner: '🌙' };

// ─── Hover Tooltip Component ─────────────────────────────────────────────────
function HoverTooltip({ children, text, side = 'top', className = 'inline-block' }) {
  const [show, setShow] = useState(false);
  const positionClasses = {
    top: 'bottom-full mb-2 left-1/2 -translate-x-1/2',
    bottom: 'top-full mt-2 left-1/2 -translate-x-1/2',
    right: 'left-full ml-2 top-1/2 -translate-y-1/2',
    left: 'right-full mr-2 top-1/2 -translate-y-1/2',
  };

  return (
    <div className={`relative ${className}`} onMouseEnter={() => setShow(true)} onMouseLeave={() => setShow(false)}>
      {children}
      {show && (
        <div className={`absolute ${positionClasses[side]} z-50 whitespace-nowrap`}>
          <div className="bg-stone-900 text-white text-xs font-semibold px-3 py-2 rounded-lg shadow-lg pointer-events-none">
            {text}
            <div className={`absolute w-2 h-2 bg-stone-900 ${
              side === 'top' ? 'top-full left-1/2 -translate-x-1/2' : 
              side === 'bottom' ? 'bottom-full left-1/2 -translate-x-1/2' :
              side === 'right' ? 'right-full top-1/2 -translate-y-1/2' :
              'left-full top-1/2 -translate-y-1/2'
            }`} style={{
              clipPath: side === 'top' ? 'polygon(0 0, 100% 0, 50% 100%)' :
                        side === 'bottom' ? 'polygon(50% 0, 100% 100%, 0 100%)' :
                        side === 'right' ? 'polygon(0 50%, 100% 0, 100% 100%)' :
                        'polygon(0 0, 100% 50%, 0 100%)'
            }} />
          </div>
        </div>
      )}
    </div>
  );
}

// Shared card border / count color per meal index
const CARD_BORDERS  = ['hover:border-brand-300', 'hover:border-green-300', 'hover:border-yellow-300'];
const COUNT_COLORS  = ['text-brand-500', 'text-green-600', 'text-yellow-600'];

function PrepCard({ p, idx, topItems }) {
  const mealLC = p.meal_type?.toLowerCase();

  // Use the org's top 3 menu items if available, otherwise show nothing
  const hasItems = topItems && topItems.length > 0;

  return (
    <HoverTooltip text={`Forecast from your own meal logs: ${p.predicted_count} diners`}>
      <div className={`bg-white rounded-2xl border-2 border-stone-100 p-3 sm:p-5 ${CARD_BORDERS[idx % 3]} hover:shadow-md transition-all cursor-pointer`}>
        <div className="mb-3">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-2xl flex-shrink-0">{MEAL_ICONS[mealLC] ?? '🍽️'}</span>
            <p className="font-black text-stone-900 text-sm capitalize">{p.meal_type}</p>
          </div>
        </div>

        <p className={`text-2xl sm:text-3xl font-black ${COUNT_COLORS[idx % 3]} mb-0.5`}>{p.predicted_count}</p>
        <p className="text-xs text-stone-400 font-medium mb-3">expected diners</p>

        <div className="space-y-1 text-xs sm:text-sm">
          {hasItems ? (
            topItems.map((item) => (
              <div key={item} className="flex justify-between font-semibold items-center gap-1">
                <span>🍽️ {item}</span>
              </div>
            ))
          ) : (
            <p className="text-stone-300 text-xs italic">Add menu items to see prep details</p>
          )}
        </div>
      </div>
    </HoverTooltip>
  );
}

// ─── empty state helpers ──────────────────────────────────────────────────────
function EmptyState({ icon, title, sub, action, onAction }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center gap-3">
      <span className="text-5xl">{icon}</span>
      <p className="font-black text-stone-700 text-base">{title}</p>
      <p className="text-stone-400 text-sm max-w-xs">{sub}</p>
      {action && (
        <button
          onClick={onAction}
          className="mt-2 bg-brand-500 hover:bg-brand-600 text-white font-semibold px-5 py-2.5 rounded-xl text-sm transition-colors"
        >
          {action}
        </button>
      )}
    </div>
  );
}

// ─── shared input styles ──────────────────────────────────────────────────────
const inp = 'w-full border border-stone-200 rounded-xl px-3 py-2 text-stone-900 font-semibold text-sm placeholder-stone-300 focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100 bg-white';
const sel = inp;

// ─── CSV Parser Helper ───────────────────────────────────────────────────────
function parseCSV(text) {
  const lines = text.trim().split('\n');
  if (lines.length < 2) return [];
  
  const headers = lines[0].split(',').map(h => h.trim().toLowerCase());
  const dishIdx = headers.findIndex(h => h.includes('dish') || h.includes('name') || h.includes('item'));
  const categoryIdx = headers.findIndex(h => h.includes('category') || h.includes('type'));
  const priceIdx = headers.findIndex(h => h.includes('price') || h.includes('selling'));
  const costIdx = headers.findIndex(h => h.includes('cost'));
  const servingIdx = headers.findIndex(h => h.includes('serving') || h.includes('size'));

  const items = [];
  for (let i = 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) continue;
    
    const cols = line.split(',').map(c => c.trim());
    if (dishIdx < 0 || !cols[dishIdx]) continue;

    items.push({
      dish_name: cols[dishIdx],
      category: categoryIdx >= 0 ? (cols[categoryIdx] || 'main').toLowerCase() : 'main',
      selling_price: priceIdx >= 0 ? parseFloat(cols[priceIdx]) || 0 : 0,
      cost_per_serving: costIdx >= 0 ? parseFloat(cols[costIdx]) || 0 : 0,
      serving_size: servingIdx >= 0 ? parseFloat(cols[servingIdx]) || 200 : 200,
    });
  }
  return items;
}

// ─── Quick-add menu items from USA preset list ────────────────────────────────
function DashboardMenuManager({ menuId, existingItems, onItemAdded }) {
  const [mode, setMode]       = useState('browse'); // 'browse' | 'manual' | 'csv'
  const [query, setQuery]     = useState('');
  const [activeCategory, setActiveCategory] = useState('all');
  const [saving, setSaving]   = useState(false);
  const [err, setErr]         = useState('');
  const [csvData, setCSVData] = useState('');
  const [parsedItems, setParsedItems] = useState([]);
  const [manualItem, setManualItem] = useState({
    dish_name: '', category: 'main', serving_size: 200,
    selling_price: 0, cost_per_serving: 0,
  });

  const existingNames = useMemo(() => new Set(existingItems.map(i => i.dish_name)), [existingItems]);

  const filtered = useMemo(() => {
    return catalog().menuItems.filter(item => {
      const matchQ = !query || item.dish_name.toLowerCase().includes(query.toLowerCase());
      const matchC = activeCategory === 'all' || item.category === activeCategory;
      const alreadyAdded = existingNames.has(item.dish_name);
      return matchQ && matchC && !alreadyAdded;
    });
  }, [query, activeCategory, existingNames]);

  const categories = useMemo(() => {
    return ['all', ...new Set(catalog().menuItems.map(i => i.category))];
  }, []);

  const saveItem = async (item) => {
    setSaving(true); setErr('');
    try {
      const payload = { ...item, recipes: [] };
      const res = await addMenuItem(menuId, payload);
      onItemAdded(res.data);
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Failed to add item');
    } finally {
      setSaving(false);
    }
  };

  const saveManual = async () => {
    if (!manualItem.dish_name.trim()) { setErr('Enter a dish name.'); return; }
    await saveItem({ ...manualItem });
    setManualItem({ dish_name: '', category: 'main', serving_size: 200, selling_price: 0, cost_per_serving: 0 });
    setMode('browse');
  };

  const handleCSVUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    
    const reader = new FileReader();
    reader.onload = (event) => {
      try {
        const text = event.target?.result;
        if (typeof text !== 'string') {
          setErr('Invalid file format');
          return;
        }
        const parsed = parseCSV(text);
        if (parsed.length === 0) {
          setErr('No valid items found in CSV. Required: dish name column');
          return;
        }
        setParsedItems(parsed);
        setErr('');
      } catch (e) {
        setErr('Failed to parse CSV file');
      }
    };
    reader.readAsText(file);
  };

  const importCSVItems = async () => {
    if (parsedItems.length === 0) {
      setErr('No items to import');
      return;
    }
    setSaving(true);
    setErr('');
    let imported = 0;
    let failed = 0;

    for (const item of parsedItems) {
      try {
        const payload = { ...item, recipes: [] };
        const res = await addMenuItem(menuId, payload);
        onItemAdded(res.data);
        imported++;
      } catch (e) {
        failed++;
      }
    }

    setSaving(false);
    setCSVData('');
    setParsedItems([]);
    setMode('browse');
    setErr(`Imported ${imported} items${failed > 0 ? `, ${failed} failed` : ''}`);
    setTimeout(() => setErr(''), 3000);
  };

  const downloadTemplate = () => {
    const template = `Dish Name,Category,Selling Price,Cost Per Serving,Serving Size (grams)
Grilled Chicken,main,12.99,3.50,200
Caesar Salad,side,8.99,2.00,150
Garlic Bread,starch,3.99,1.00,100
Fish Tacos,main,14.99,4.50,250
Steamed Broccoli,side,5.99,1.50,120`;
    
    const blob = new Blob([template], { type: 'text/csv' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'menu_template.csv';
    a.click();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3">
      {err && (
        <div className="flex items-center gap-2 p-2.5 bg-red-50 border border-red-100 rounded-xl text-xs text-red-600 font-semibold">
          <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" /> {err}
        </div>
      )}

      {/* Mode toggle */}
      <div className="grid grid-cols-3 gap-1.5 sm:gap-2 w-full">
        <button
          type="button"
          onClick={() => setMode('browse')}
          className={`w-full py-2 px-1 sm:px-3 rounded-lg sm:rounded-xl text-xs font-bold border transition-colors text-center truncate ${mode === 'browse' ? 'bg-brand-500 text-white border-brand-500' : 'bg-white text-stone-600 border-stone-200 hover:bg-stone-50'}`}
        >
          🇺🇸 Browse
        </button>
        <button
          type="button"
          onClick={() => setMode('manual')}
          className={`w-full py-2 px-1 sm:px-3 rounded-lg sm:rounded-xl text-xs font-bold border transition-colors text-center truncate ${mode === 'manual' ? 'bg-brand-500 text-white border-brand-500' : 'bg-white text-stone-600 border-stone-200 hover:bg-stone-50'}`}
        >
          ✏️ Custom
        </button>
        <button
          type="button"
          onClick={() => setMode('csv')}
          className={`w-full py-2 px-1 sm:px-3 rounded-lg sm:rounded-xl text-xs font-bold border transition-colors text-center truncate ${mode === 'csv' ? 'bg-brand-500 text-white border-brand-500' : 'bg-white text-stone-600 border-stone-200 hover:bg-stone-50'}`}
        >
          📊 CSV
        </button>
      </div>

      {mode === 'browse' && (
        <>
          {/* Search */}
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-stone-400" />
            <input
              type="text"
              placeholder="Search dishes…"
              value={query}
              onChange={e => setQuery(e.target.value)}
              className="w-full pl-9 pr-8 py-2 border border-stone-200 rounded-xl text-sm text-stone-800 placeholder-stone-400 focus:outline-none focus:border-brand-400 bg-white font-semibold"
            />
            {query && (
              <button onClick={() => setQuery('')} className="absolute right-3 top-1/2 -translate-y-1/2 text-stone-400 hover:text-stone-600">
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Category chips */}
          <div className="flex gap-1 overflow-x-auto pb-1 -mx-0.5 px-0.5">
            {categories.map(cat => {
              const meta = CATEGORY_META[cat];
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setActiveCategory(cat)}
                  className={`flex-shrink-0 px-2 sm:px-3 py-1 rounded-full text-xs font-bold transition-colors whitespace-nowrap ${
                    activeCategory === cat ? 'bg-brand-500 text-white' : 'bg-stone-100 text-stone-500 hover:bg-stone-200'
                  }`}
                >
                  {cat === 'all' ? '🍽️ All' : `${meta?.emoji ?? ''} ${meta?.label ?? cat}`}
                </button>
              );
            })}
          </div>

          {/* Results */}
          <div className="max-h-52 overflow-y-auto border border-stone-100 rounded-xl bg-stone-50 p-2 w-full">
            {filtered.length === 0 ? (
              <p className="text-center text-stone-400 text-xs py-6 font-semibold">
                {query ? `No matches for "${query}"` : 'All items in this category are already on your menu'}
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5 w-full">
                {filtered.map(item => (
                  <button
                    key={item.dish_name}
                    type="button"
                    disabled={saving}
                    onClick={() => saveItem(item)}
                    className="max-w-full px-2 sm:px-3 py-1.5 bg-white hover:bg-brand-50 border border-stone-200 hover:border-brand-300 rounded-lg text-xs font-semibold text-stone-700 hover:text-brand-700 transition-colors flex items-center gap-1 disabled:opacity-50 min-w-0"
                  >
                    {saving ? <Loader2 className="w-3 h-3 animate-spin flex-shrink-0" /> : <Plus className="w-3 h-3 flex-shrink-0" />}
                    <span className="truncate">{item.dish_name}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {mode === 'manual' && (
        <div className="space-y-2 p-2 sm:p-3 bg-stone-50 rounded-lg sm:rounded-xl border border-stone-100 w-full">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full">
            <input
              type="text"
              placeholder="Dish name *"
              value={manualItem.dish_name}
              onChange={e => setManualItem(p => ({ ...p, dish_name: e.target.value }))}
              className={inp}
            />
            <select
              value={manualItem.category}
              onChange={e => setManualItem(p => ({ ...p, category: e.target.value }))}
              className={sel}
            >
              {Object.entries(CATEGORY_META).map(([val, meta]) => (
                <option key={val} value={val}>{meta.emoji} {meta.label}</option>
              ))}
            </select>
            <input
              type="number" step="any" min="0" placeholder={`Selling price (${marketInfo().symbol})`}
              value={manualItem.selling_price || ''}
              onChange={e => setManualItem(p => ({ ...p, selling_price: parseFloat(e.target.value) || 0 }))}
              className={inp}
            />
            <input
              type="number" step="any" min="0" placeholder="Cost per serving ($)"
              value={manualItem.cost_per_serving || ''}
              onChange={e => setManualItem(p => ({ ...p, cost_per_serving: parseFloat(e.target.value) || 0 }))}
              className={inp}
            />
          </div>
          <button
            onClick={saveManual}
            disabled={saving || !manualItem.dish_name.trim()}
            className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white font-bold py-2 rounded-lg sm:rounded-xl text-xs sm:text-sm transition-colors flex items-center justify-center gap-2"
          >
            {saving ? <Loader2 className="w-3 h-3 sm:w-4 sm:h-4 animate-spin" /> : <Plus className="w-3 h-3 sm:w-4 sm:h-4" />}
            {saving ? 'Adding…' : 'Add Item'}
          </button>
        </div>
      )}

      {mode === 'csv' && (
        <div className="space-y-3 p-2 sm:p-3 bg-stone-50 rounded-lg sm:rounded-xl border border-stone-100">
          <div className="flex items-center justify-between mb-2">
            <p className="text-xs font-bold text-stone-700 uppercase tracking-widest">📊 Import CSV</p>
            <button
              onClick={downloadTemplate}
              className="text-xs font-bold text-brand-600 hover:text-brand-700 underline"
            >
              📥 Template
            </button>
          </div>

          {/* File Upload */}
          <div className="border-2 border-dashed border-brand-300 rounded-lg p-3 sm:p-4 bg-white hover:bg-brand-50 transition-colors">
            <label className="flex flex-col items-center gap-2 cursor-pointer">
              <div className="text-2xl sm:text-3xl">📁</div>
              <div className="text-center">
                <p className="text-xs font-bold text-stone-900">Click to upload CSV</p>
                <p className="text-xs text-stone-500 mt-1 hidden sm:block">or drag and drop</p>
              </div>
              <input
                type="file"
                accept=".csv,.txt"
                onChange={handleCSVUpload}
                className="hidden"
              />
            </label>
          </div>

          {/* CSV Data Preview */}
          {parsedItems.length > 0 && (
            <div>
              <p className="text-xs font-bold text-stone-700 mb-2">📋 {parsedItems.length} items found:</p>
              <div className="max-h-36 sm:max-h-48 overflow-y-auto border border-stone-200 rounded-lg bg-white p-2 space-y-1">
                {parsedItems.map((item, idx) => (
                  <div key={idx} className="flex items-center justify-between px-2 py-1.5 bg-stone-50 rounded text-xs border border-stone-100">
                    <div className="flex-1 min-w-0">
                      <p className="font-semibold text-stone-900 truncate">{item.dish_name}</p>
                      <p className="text-stone-500 text-[10px] mt-0.5 truncate">
                        {CATEGORY_META[item.category]?.label || item.category} 
                        {item.selling_price > 0 ? ` · ${money(item.selling_price, 2)}` : ''}
                      </p>
                    </div>
                    <span className="text-brand-600 font-bold ml-2 flex-shrink-0">✓</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Import Button */}
          <button
            onClick={importCSVItems}
            disabled={saving || parsedItems.length === 0}
            className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white font-bold py-2 sm:py-2.5 rounded-lg sm:rounded-xl text-xs sm:text-sm transition-colors flex items-center justify-center gap-2"
          >
            {saving ? (
              <>
                <Loader2 className="w-3 h-3 sm:w-4 sm:h-4 animate-spin" />
                <span className="hidden sm:inline">Importing…</span>
                <span className="sm:hidden">Import</span>
              </>
            ) : (
              <>
                <Plus className="w-3 h-3 sm:w-4 sm:h-4" />
                Import ({parsedItems.length})
              </>
            )}
          </button>

          {/* Help Text */}
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-2 text-xs text-blue-700 font-semibold">
            <p className="mb-1">📝 CSV Format:</p>
            <p className="text-blue-600 truncate">Dish Name, Category, Selling Price, Cost, Size</p>
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Quick-add ingredients from USA preset list ───────────────────────────────
function DashboardIngredientManager({ existingIngredients, onIngredientAdded }) {
  const [mode, setMode]       = useState('browse');
  const [query, setQuery]     = useState('');
  const [activeCategory, setActiveCategory] = useState('all');
  const [saving, setSaving]   = useState(false);
  const [err, setErr]         = useState('');
  const [manualIng, setManualIng] = useState({ name: '', unit: catalog().defaultUnit, unit_cost: 0 });

  const existingNames = useMemo(() => new Set(existingIngredients.map(i => i.name)), [existingIngredients]);

  const filtered = useMemo(() => {
    return catalog().ingredients.filter(ing => {
      const matchQ = !query || ing.name.toLowerCase().includes(query.toLowerCase());
      const matchC = activeCategory === 'all' || ing.category === activeCategory;
      return matchQ && matchC && !existingNames.has(ing.name);
    });
  }, [query, activeCategory, existingNames]);

  const units = catalog().units;

  const saveIngredient = async (ing) => {
    setSaving(true); setErr('');
    try {
      const { category: _c, ...payload } = ing;
      const res = await createIngredient(payload);
      onIngredientAdded(res.data);
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Failed to add ingredient');
    } finally {
      setSaving(false);
    }
  };

  const saveManual = async () => {
    if (!manualIng.name.trim()) { setErr('Enter an ingredient name.'); return; }
    const res = await createIngredient({ ...manualIng });
    onIngredientAdded(res.data);
    setManualIng({ name: '', unit: catalog().defaultUnit, unit_cost: 0 });
    setMode('browse');
  };

  return (
    <div className="space-y-3">
      {err && (
        <div className="flex items-center gap-2 p-2.5 bg-red-50 border border-red-100 rounded-xl text-xs text-red-600 font-semibold">
          <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" /> {err}
        </div>
      )}

      {/* Mode toggle */}
      <div className="grid grid-cols-2 gap-2 w-full">
        <button
          type="button"
          onClick={() => setMode('browse')}
          className={`w-full py-2 px-2 sm:px-3 rounded-lg sm:rounded-xl text-xs font-bold border transition-colors text-center truncate ${mode === 'browse' ? 'bg-brand-500 text-white border-brand-500' : 'bg-white text-stone-600 border-stone-200 hover:bg-stone-50'}`}
        >
          🇺🇸 Browse
        </button>
        <button
          type="button"
          onClick={() => setMode('manual')}
          className={`w-full py-2 px-2 sm:px-3 rounded-lg sm:rounded-xl text-xs font-bold border transition-colors text-center truncate ${mode === 'manual' ? 'bg-brand-500 text-white border-brand-500' : 'bg-white text-stone-600 border-stone-200 hover:bg-stone-50'}`}
        >
          ✏️ Custom
        </button>
      </div>

      {mode === 'browse' && (
        <>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-stone-400" />
            <input
              type="text"
              placeholder="Search ingredients…"
              value={query}
              onChange={e => setQuery(e.target.value)}
              className="w-full pl-9 pr-8 py-2 border border-stone-200 rounded-xl text-sm text-stone-800 placeholder-stone-400 focus:outline-none focus:border-brand-400 bg-white font-semibold"
            />
            {query && (
              <button onClick={() => setQuery('')} className="absolute right-3 top-1/2 -translate-y-1/2 text-stone-400 hover:text-stone-600">
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Category chips */}
          <div className="flex gap-1 overflow-x-auto pb-1 -mx-0.5 px-0.5">
            {['all', ...catalog().ingredientCategories].map(cat => (
              <button
                key={cat}
                type="button"
                onClick={() => setActiveCategory(cat)}
                className={`flex-shrink-0 px-2 sm:px-3 py-1 rounded-full text-xs font-bold transition-colors whitespace-nowrap ${
                  activeCategory === cat ? 'bg-brand-500 text-white' : 'bg-stone-100 text-stone-500 hover:bg-stone-200'
                }`}
              >
                {cat === 'all' ? '🧺 All' : cat}
              </button>
            ))}
          </div>

          <div className="max-h-52 overflow-y-auto border border-stone-100 rounded-xl bg-stone-50 p-2 w-full">
            {filtered.length === 0 ? (
              <p className="text-center text-stone-400 text-xs py-6 font-semibold">
                {query ? `No matches for "${query}"` : 'All items already added'}
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5 w-full">
                {filtered.map(ing => (
                  <button
                    key={ing.name}
                    type="button"
                    disabled={saving}
                    onClick={() => saveIngredient(ing)}
                    className="max-w-full px-2 sm:px-3 py-1.5 bg-white hover:bg-brand-50 border border-stone-200 hover:border-brand-300 rounded-lg text-xs font-semibold text-stone-700 hover:text-brand-700 transition-colors flex items-center gap-1 disabled:opacity-50 min-w-0"
                  >
                    {saving ? <Loader2 className="w-3 h-3 animate-spin flex-shrink-0" /> : <Plus className="w-3 h-3 flex-shrink-0" />}
                    <span className="truncate">{ing.name}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {mode === 'manual' && (
        <div className="space-y-2 p-2 sm:p-3 bg-stone-50 rounded-lg sm:rounded-xl border border-stone-100">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input
              type="text"
              placeholder="Ingredient name *"
              value={manualIng.name}
              onChange={e => setManualIng(p => ({ ...p, name: e.target.value }))}
              className={inp}
            />
            <select
              value={manualIng.unit}
              onChange={e => setManualIng(p => ({ ...p, unit: e.target.value }))}
              className={sel}
            >
              {units.map(u => <option key={u} value={u}>{u}</option>)}
            </select>
            <input
              type="number" step="any" min="0" placeholder="$ per unit"
              value={manualIng.unit_cost || ''}
              onChange={e => setManualIng(p => ({ ...p, unit_cost: parseFloat(e.target.value) || 0 }))}
              className={inp}
            />
          </div>
          <button
            onClick={saveManual}
            disabled={saving || !manualIng.name.trim()}
            className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white font-bold py-2 rounded-lg sm:rounded-xl text-xs sm:text-sm transition-colors flex items-center justify-center gap-2"
          >
            {saving ? <Loader2 className="w-3 h-3 sm:w-4 sm:h-4 animate-spin" /> : <Plus className="w-3 h-3 sm:w-4 sm:h-4" />}
            {saving ? 'Adding…' : 'Add Ingredient'}
          </button>
        </div>
      )}
    </div>
  );
}

// ─── Collapsible menu/ingredient management panel ─────────────────────────────
// ─── Enhanced Stat Card with Tooltip ─────────────────────────────────────────
function EnhancedStatCard({ icon, label, value, sub, color, tooltip }) {
  return (
    <HoverTooltip text={tooltip || label}>
      <div className="cursor-pointer">
        <StatCard icon={icon} label={label} value={value} sub={sub} color={color} />
      </div>
    </HoverTooltip>
  );
}

// ─── Quick Tips Section ─────────────────────────────────────────────────────
function QuickTipsSection() {
  const tips = [
    { icon: '💡', title: 'Prep Early', desc: 'Start prep 2 hours before peak service' },
    { icon: '📊', title: 'Track Accurately', desc: 'Log waste daily for better predictions' },
    { icon: '🎯', title: 'Check Before Ordering', desc: 'Review the forecast before placing weekend orders' },
    { icon: '♻️', title: 'Reduce Waste', desc: 'Use slow-selling items in specials' },
  ];

  return <QuickTipsBar title="💡 Quick Tips" tips={tips} />;
}

function MenuManagementSection() {
  const [open, setOpen]             = useState(false);
  const [activeTab, setActiveTab]   = useState('menu'); // 'menu' | 'ingredients'
  const [menuId, setMenuId]         = useState(null);
  const [menuItems, setMenuItems]   = useState([]);
  const [ingredients, setIngredients] = useState([]);
  const [loadingData, setLoadingData] = useState(false);
  const [loadErr, setLoadErr]       = useState('');

  const locationId = parseInt(localStorage.getItem('location_id') || '1');

  const loadData = async () => {
    if (loadingData) return;
    setLoadingData(true); setLoadErr('');
    try {
      const [menusRes, ingsRes] = await Promise.all([
        getMenus(locationId),
        getIngredients(),
      ]);
      const menus = menusRes.data || [];
      if (menus.length > 0) {
        setMenuId(menus[0].id);
        setMenuItems(menus[0].items || []);
      }
      setIngredients(ingsRes.data || []);
    } catch (e) {
      setLoadErr('Could not load menu data.');
    } finally {
      setLoadingData(false);
    }
  };

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (next && !menuId && !loadingData) {
      loadData();
    }
  };

  return (
    <div className="w-full max-w-full bg-white rounded-2xl border-2 border-stone-100 shadow-sm overflow-hidden">
      {/* Header — always visible */}
      <button
        type="button"
        onClick={handleToggle}
        className="w-full flex items-center justify-between px-4 sm:px-5 py-4 hover:bg-stone-50 transition-colors"
      >
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0 flex-1 pr-2">
          <span className="text-2xl shrink-0">📋</span>
          <div className="text-left min-w-0 flex-1">
            <p className="font-black text-stone-900 text-sm sm:text-base truncate">Menu &amp; Ingredients</p>
            <p className="text-stone-400 text-xs font-semibold mt-0.5 truncate">
              {open ? 'Manage your dishes and pantry' : 'Add or update menu items and ingredients'}
            </p>
          </div>
        </div>
        {open ? <ChevronUp className="w-5 h-5 text-stone-400 shrink-0" /> : <ChevronDown className="w-5 h-5 text-stone-400 shrink-0" />}
      </button>

      {open && (
        <div className="border-t border-stone-100 p-3 sm:p-5 w-full max-w-full overflow-hidden">
          {loadErr && (
            <div className="mb-3 flex items-center gap-2 p-2.5 bg-red-50 border border-red-100 rounded-xl text-xs text-red-600 font-semibold">
              <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" /> {loadErr}
            </div>
          )}

          {loadingData ? (
            <div className="flex items-center justify-center py-8 sm:py-10">
              <Loader2 className="w-5 h-5 text-brand-500 animate-spin mr-2" />
              <span className="text-stone-500 font-semibold text-sm">Loading…</span>
            </div>
          ) : (
            <>
              {/* Tabs */}
              <div className="grid grid-cols-2 gap-2 mb-4 w-full">
                <button
                  type="button"
                  onClick={() => setActiveTab('menu')}
                  className={`w-full min-w-0 flex items-center justify-center gap-1.5 py-2.5 px-2 rounded-lg sm:rounded-xl text-xs sm:text-sm font-bold border transition-colors ${
                    activeTab === 'menu'
                      ? 'bg-brand-500 text-white border-brand-500 shadow-sm'
                      : 'bg-stone-50 text-stone-600 border-stone-200 hover:bg-stone-100'
                  }`}
                >
                  <BookOpen className="w-3.5 h-3.5 sm:w-4 sm:h-4 shrink-0" />
                  <span className="truncate">Menu</span>
                  {menuItems.length > 0 && (
                    <span className={`shrink-0 text-[10px] sm:text-xs px-1.5 py-0.5 rounded-full font-black ${activeTab === 'menu' ? 'bg-white/20 text-white' : 'bg-brand-100 text-brand-600'}`}>
                      {menuItems.length}
                    </span>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('ingredients')}
                  className={`w-full min-w-0 flex items-center justify-center gap-1.5 py-2.5 px-2 rounded-lg sm:rounded-xl text-xs sm:text-sm font-bold border transition-colors ${
                    activeTab === 'ingredients'
                      ? 'bg-brand-500 text-white border-brand-500 shadow-sm'
                      : 'bg-stone-50 text-stone-600 border-stone-200 hover:bg-stone-100'
                  }`}
                >
                  <ShoppingBasket className="w-3.5 h-3.5 sm:w-4 sm:h-4 shrink-0" />
                  <span className="truncate">Ingredients</span>
                  {ingredients.length > 0 && (
                    <span className={`shrink-0 text-[10px] sm:text-xs px-1.5 py-0.5 rounded-full font-black ${activeTab === 'ingredients' ? 'bg-white/20 text-white' : 'bg-brand-100 text-brand-600'}`}>
                      {ingredients.length}
                    </span>
                  )}
                </button>
              </div>

              {/* Menu Items tab */}
              {activeTab === 'menu' && (
                <div className="space-y-4 w-full max-w-full">
                  {menuId ? (
                    <DashboardMenuManager
                      menuId={menuId}
                      existingItems={menuItems}
                      onItemAdded={(item) => setMenuItems(p => [...p, item])}
                    />
                  ) : (
                    <p className="text-center text-stone-400 text-sm font-semibold py-6">
                      No menu found for your location. Please complete onboarding first.
                    </p>
                  )}

                  {/* Current items list */}
                  {menuItems.length > 0 && (
                    <div>
                      <p className="text-[11px] font-black uppercase tracking-widest text-stone-400 mb-2">
                        Current Menu ({menuItems.length} items)
                      </p>
                      <div className="space-y-1.5 max-h-40 sm:max-h-48 overflow-y-auto">
                        {menuItems.map((item) => (
                          <div key={item.id ?? item.dish_name} className="flex items-center justify-between px-3 py-2 bg-stone-50 rounded-lg border border-stone-100 gap-2">
                            <div className="flex items-center gap-2 min-w-0 flex-1">
                              <span className="text-base flex-shrink-0">
                                {CATEGORY_META[item.category]?.emoji ?? '🍽️'}
                              </span>
                              <div className="min-w-0 flex-1">
                                <p className="text-sm font-bold text-stone-800 truncate">{item.dish_name}</p>
                                <p className="text-xs text-stone-400 font-semibold truncate">
                                  {CATEGORY_META[item.category]?.label ?? item.category}
                                  {item.selling_price > 0 ? ` · ${money(item.selling_price, 2)}` : ''}
                                </p>
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Ingredients tab */}
              {activeTab === 'ingredients' && (
                <div className="space-y-4 w-full max-w-full">
                  <DashboardIngredientManager
                    existingIngredients={ingredients}
                    onIngredientAdded={(ing) => setIngredients(p => [...p, ing])}
                  />

                  {/* Current ingredients list */}
                  {ingredients.length > 0 && (
                    <div>
                      <p className="text-[11px] font-black uppercase tracking-widest text-stone-400 mb-2">
                        Pantry ({ingredients.length} ingredients)
                      </p>
                      <div className="space-y-1.5 max-h-40 sm:max-h-48 overflow-y-auto">
                        {ingredients.map((ing) => (
                          <div key={ing.id ?? ing.name} className="flex items-start justify-between px-3 py-2 bg-stone-50 rounded-lg border border-stone-100 gap-2">
                            <div className="flex-1 min-w-0">
                              <p className="text-sm font-bold text-stone-800 truncate">{ing.name}</p>
                              <p className="text-xs text-stone-400 font-semibold truncate">
                                {ing.unit} · ${ing.unit_cost?.toFixed(2)}/unit
                                {ing.supplier ? ` · ${ing.supplier}` : ''}
                              </p>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const [stats,    setStats]    = useState(null);
  const [history,  setHistory]  = useState([]);
  const [upcoming, setUpcoming] = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [subscription, setSubscription] = useState({ status: 'free-trial', trial_days_remaining: 14 });
  const [topItems, setTopItems] = useState([]);

  const today = new Date().toLocaleDateString(marketInfo().locale, {
    weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
  });

  useEffect(() => {
    // Each card loads on its own: one failing request (e.g. no predictions yet) must not blank the whole page.
    // Upcoming predictions belong to a location, so use the signed-in user's own location, never a default id.
    const locId = Number(localStorage.getItem('selected_location_id') || localStorage.getItem('location_id')) || null;
    Promise.allSettled([
      getDashboardStats(),
      getMealHistory(30),
      locId ? getUpcomingPredictions(locId) : Promise.resolve({ data: [] }),
      getSubscriptionStatus(),
      getTopMenuItems(3),
    ])
      .then(([s, h, u, sub, items]) => {
        const ok = (r) => (r.status === 'fulfilled' ? r.value?.data : null);
        if (ok(s)) setStats(ok(s));
        if (ok(h)) setHistory(ok(h));
        setUpcoming(Array.isArray(ok(u)) ? ok(u) : []);
        if (ok(sub)) setSubscription(ok(sub));
        if (Array.isArray(ok(items))) setTopItems(ok(items).map(i => i.name));
        [s, h, u, sub, items].filter((r) => r.status === 'rejected')
          .forEach((r) => console.warn('Dashboard: a request failed', r.reason?.config?.url, r.reason?.response?.status));
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-brand-500 font-bold text-lg animate-pulse">Loading dashboard…</div>
      </div>
    );
  }

  // Display data from API, or empty defaults if not available
  const displayStats    = stats || {};
  const displayUpcoming = upcoming || [];
  const displayHistory  = history || [];

  return (
    <div style={{ fontFamily: "Inter, 'Inter Fallback', system-ui, sans-serif" }} className="w-full max-w-full overflow-x-hidden">
      <div className="max-w-7xl mx-auto px-1 sm:px-6 py-4 sm:py-5 space-y-5 w-full">

        {/* Hero banner with hover effect */}
        <HoverTooltip text="Your real-time kitchen command center" className="block w-full">
          <div className="bg-gradient-to-r from-brand-500 to-orange-500 rounded-2xl p-5 sm:p-7 text-white cursor-pointer hover:shadow-lg transition-all">
            <div className="flex flex-col sm:flex-row items-start justify-between gap-4">
              <div>
                <p className="text-xs font-black uppercase tracking-widest text-yellow-100 mb-2">
                  Classic dashboard · meal-period logs
                </p>
                <h1 className="text-3xl sm:text-4xl font-black leading-tight mb-3" style={{ letterSpacing: '-0.02em' }}>
                  Kitchen Dashboard
                </h1>
                <p className="text-orange-100 text-base sm:text-lg leading-relaxed hidden sm:block">
                  For item-level forecasts, prep lists and purchasing, use the Today page.
                </p>
                <p className="text-yellow-100 text-sm mt-2 font-semibold">{today}</p>
              </div>
              <button
                onClick={() => navigate('/analytics')}
                className="flex-shrink-0 bg-white text-brand-600 hover:bg-orange-50 font-semibold px-5 py-2.5 rounded-xl transition-colors shadow-lg text-base"
              >
                📊 Analytics
              </button>
            </div>
          </div>
        </HoverTooltip>

        {/* Subscription Status */}
        <SubscriptionCard />

        {/* Page header */}
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <h2 className="text-2xl font-black text-stone-900" style={{ letterSpacing: '-0.02em' }}>
            Today's Status
          </h2>
          <div className="flex items-center gap-2 flex-wrap">
            <HoverTooltip text="Check current inventory levels">
              <button
                onClick={() => navigate('/inventory')}
                className="bg-stone-100 hover:bg-stone-200 text-stone-700 font-semibold px-3 py-2 rounded-xl text-sm transition-colors cursor-pointer"
              >
                📦 Inventory
              </button>
            </HoverTooltip>
            <HoverTooltip text="Log today's meal service data">
              <button
                onClick={() => navigate('/quick-entry')}
                className="bg-green-500 hover:bg-green-600 text-white font-semibold px-4 py-2 rounded-xl text-sm transition-colors cursor-pointer"
              >
                ➕ Quick Entry
              </button>
            </HoverTooltip>
          </div>
        </div>

        {/* Stat Cards with Tooltips */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <EnhancedStatCard
            icon="🍽️"
            label="Meals Logged"
            value={(displayStats?.total_meals_logged ?? 0).toLocaleString()}
            sub="total records"
            color="orange"
            tooltip="Total meal service records logged this month"
          />
          <EnhancedStatCard
            icon="🗑️"
            label="Avg Waste"
            value={formatWeight(displayStats?.avg_waste_lbs ?? 0)}
            sub="per meal"
            color="red"
            tooltip="Average food waste per service period"
          />
          <EnhancedStatCard
            icon="📉"
            label="Waste Reduction"
            value={`${displayStats?.waste_reduction_pct ?? 0}%`}
            sub="vs last week"
            color="green"
            tooltip="Percentage improvement in waste reduction"
          />
          <EnhancedStatCard
            icon="💰"
            label="Est. Savings"
            value={money(displayStats?.total_money_saved ?? 0)}
            sub="from optimization"
            color="yellow"
            tooltip="Estimated cost savings from AI optimization"
          />
        </div>

        {/* Quick Tips Section */}
        <QuickTipsSection />

        {/* Tomorrow's prep guide */}
        <section>
          <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
            <h2 className="text-xl font-black text-stone-900 flex items-center gap-2">
              🍳 Tomorrow's Prep Plan
            </h2>
            <HoverTooltip text="View full forecast for next 7 days">
              <button
                onClick={() => navigate('/predictions')}
                className="text-brand-500 text-sm font-bold hover:text-brand-600 transition-colors cursor-pointer"
              >
                Full predictions →
              </button>
            </HoverTooltip>
          </div>
          {displayUpcoming.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {displayUpcoming.map((p, idx) => (
                <PrepCard key={p.meal_type} p={p} idx={idx} topItems={topItems} />
              ))}
            </div>
          ) : (
            <div className="bg-white rounded-2xl border-2 border-dashed border-stone-200 py-2">
              <EmptyState
                icon="🍳"
                title="No prep plan yet"
                sub="Log your first meal entry and the AI will generate tomorrow's prep guide here."
                action="➕ Add Meal Entry"
                onAction={() => navigate('/quick-entry')}
              />
            </div>
          )}
        </section>

        {/* Charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <HoverTooltip text="Weekly waste trends and patterns">
            <div className="bg-white rounded-2xl border-2 border-green-100 p-5 shadow-sm cursor-pointer hover:shadow-md transition-all">
              <h3 className="font-black text-green-700 mb-4 text-lg flex items-center gap-2">
                📊 Weekly Food Waste ({weightUnit()})
              </h3>
              {displayStats?.weekly_waste?.length > 0 ? (
                <WasteChart data={displayStats.weekly_waste} />
              ) : (
                <EmptyState
                  icon="📊"
                  title="No waste data yet"
                  sub="Add meal logs to see your weekly waste trend here."
                />
              )}
            </div>
          </HoverTooltip>
          <HoverTooltip text="Demand forecasting trends over 14 days">
            <div className="bg-white rounded-2xl border-2 border-yellow-100 p-5 shadow-sm cursor-pointer hover:shadow-md transition-all">
              <h3 className="font-black text-yellow-700 mb-4 text-lg flex items-center gap-2">
                📈 Demand Trend (14 days)
              </h3>
              {displayHistory?.length > 0 ? (
                <DemandTrendChart data={displayHistory} />
              ) : (
                <EmptyState
                  icon="📈"
                  title="No demand history yet"
                  sub="Your demand trend chart will appear here once you start logging meals."
                  action="➕ Log a Meal"
                  onAction={() => navigate('/quick-entry')}
                />
              )}
            </div>
          </HoverTooltip>
        </div>

        {/* Menu & Ingredients management */}
        <div className="w-full max-w-full">
          <MenuManagementSection />
        </div>

      </div>
    </div>
  );
}
