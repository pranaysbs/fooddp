import React, { useRef, useState } from 'react';
import { uploadInventoryFile } from '../api/api';
import QuickTipsBar from '../components/QuickTipsBar';

const TEMPLATE_HEADERS = 'name,unit,current_stock,reorder_level,avg_daily_usage,unit_cost,supplier';
const TEMPLATE_ROWS = [
  'Chicken Breast,lbs,176,44,26,3.50,FreshFarm Co.',
  'Ground Beef,lbs,110,30,18,4.20,TexasMeats',
  'Cooking Oil,fl oz,2000,500,280,0.08,OilDepot',
].join('\n');
const CSV_SAMPLE = `${TEMPLATE_HEADERS}\n${TEMPLATE_ROWS}`;

function SavingsCard({ savings }) {
  return (
    <div className="bg-green-50 border-2 border-green-200 rounded-2xl p-5 space-y-4">
      <div className="flex items-center gap-2">
        <span className="text-2xl">💡</span>
        <h3 className="font-black text-green-800 text-base">AI Waste Savings Estimate</h3>
      </div>

      <p className="text-green-700 text-sm leading-relaxed">{savings.note}</p>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white rounded-xl p-3 text-center shadow-sm">
          <p className="text-2xl font-black text-red-500">{savings.items_at_risk}</p>
          <p className="text-sm sm:text-xs text-stone-500 font-semibold mt-0.5">Items Over-stocked</p>
        </div>
        <div className="bg-white rounded-xl p-3 text-center shadow-sm">
          <p className="text-2xl font-black text-orange-500">
            {savings.total_excess_stock_units.toLocaleString()}
          </p>
          <p className="text-sm sm:text-xs text-stone-500 font-semibold mt-0.5">Excess Units</p>
        </div>
        <div className="bg-white rounded-xl p-3 text-center shadow-sm">
          <p className="text-2xl font-black text-amber-600">
            ${savings.estimated_cost_at_risk.toLocaleString()}
          </p>
          <p className="text-sm sm:text-xs text-stone-500 font-semibold mt-0.5">Cost at Risk</p>
        </div>
        <div className="bg-white rounded-xl p-3 text-center shadow-sm">
          <p className="text-2xl font-black text-green-600">
            ${savings.estimated_savings_usd.toLocaleString()}
          </p>
          <p className="text-sm sm:text-xs text-stone-500 font-semibold mt-0.5">Est. Savings</p>
        </div>
      </div>

      <div className="bg-green-100 rounded-xl px-4 py-3 text-base sm:text-sm text-green-800 font-medium">
        🌱 AI demand prediction could prevent{' '}
        <strong>{savings.waste_units_potentially_saved} units</strong> of waste - a{' '}
        <strong>{savings.reduction_rate_pct}% reduction</strong> in over-stocking.
      </div>
    </div>
  );
}

export default function Inventory() {
  const fileRef = useRef(null);
  const [locationId, setLocationId] = useState('1');
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [dragOver, setDragOver] = useState(false);

  const handleFile = (f) => {
    if (!f) return;
    const ok = f.name.endsWith('.csv') || f.name.endsWith('.xlsx') || f.name.endsWith('.xls');
    if (!ok) {
      setError('Only .csv, .xlsx, or .xls files are supported.');
      return;
    }
    setError('');
    setResult(null);
    setFile(f);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped) handleFile(dropped);
  };

  const handleUpload = async () => {
    if (!file) { setError('Please select a file first.'); return; }
    if (!locationId || isNaN(Number(locationId))) {
      setError('Enter a valid location ID.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const res = await uploadInventoryFile(Number(locationId), file);
      setResult(res.data);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        'Upload failed. Make sure the backend is running and your file matches the template.'
      );
    } finally {
      setLoading(false);
    }
  };

  const downloadTemplate = () => {
    const blob = new Blob([CSV_SAMPLE], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'inventory_template.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div style={{ fontFamily: "Inter, 'Inter Fallback', system-ui, sans-serif" }}>
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-5 space-y-5">
        {/* Quick Tips */}
        <QuickTipsBar 
          title="📦 Inventory Tips" 
          tips={[
            { icon: '📊', title: 'Stock Levels', desc: 'Set reorder points based on actual demand' },
            { icon: '🔍', title: 'Track Usage', desc: 'Monitor daily usage patterns to forecast needs' },
            { icon: '💰', title: 'Cost Impact', desc: 'Overstocking costs money - match predictions' },
            { icon: '📥', title: 'Regular Updates', desc: 'Upload new inventory data weekly for accuracy' },
          ]}
        />

        {/* Page header */}
        <div>
          <h1 className="text-2xl font-black text-stone-900" style={{ letterSpacing: '-0.02em' }}>
            📦 Inventory Upload
          </h1>
          <p className="text-stone-500 text-base sm:text-sm mt-1">
            Import your ingredients from a CSV or Excel file, then see how much waste AI demand
            prediction could save you.
          </p>
        </div>

        {/* How it works */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {[
            { icon: '📁', title: 'Upload File', desc: 'CSV or Excel with your inventory data' },
            { icon: '🤖', title: 'AI Analysis', desc: 'We calculate over-stocking vs demand' },
            { icon: '💰', title: 'See Savings', desc: 'Estimated cost & waste reduction' },
          ].map((s) => (
            <div key={s.title} className="bg-stone-50 rounded-xl p-4 text-center border border-stone-100">
              <span className="text-2xl block mb-2">{s.icon}</span>
              <p className="font-bold text-stone-800 text-base sm:text-sm">{s.title}</p>
              <p className="text-sm sm:text-xs text-stone-500 mt-0.5">{s.desc}</p>
            </div>
          ))}
        </div>

        {/* Template download */}
        <div className="flex items-center justify-between bg-brand-50 border border-brand-200 rounded-xl px-4 py-3">
          <div>
            <p className="text-base sm:text-sm font-bold text-brand-800">Need the template?</p>
            <p className="text-sm sm:text-xs text-brand-600 mt-0.5">
              Download a sample CSV with the correct column headers
            </p>
          </div>
          <button
            onClick={downloadTemplate}
            className="bg-brand-500 hover:bg-brand-600 text-white text-sm sm:text-xs font-bold px-3 py-2 rounded-lg transition-colors flex-shrink-0 ml-3"
          >
            ⬇ Template
          </button>
        </div>

        {/* Location ID */}
        <div>
          <label className="block text-sm sm:text-xs font-bold uppercase tracking-wider text-stone-400 mb-1.5">
            Location ID
          </label>
          <input
            type="number"
            min="1"
            value={locationId}
            onChange={(e) => setLocationId(e.target.value)}
            placeholder="e.g. 1"
            className="w-full sm:w-40 border-2 border-stone-200 rounded-xl px-4 py-2.5 text-sm font-medium text-stone-900 focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-200 transition-all"
          />
          <p className="text-sm sm:text-xs text-stone-400 mt-1">
            The location this inventory belongs to. Default is <strong>1</strong>.
          </p>
        </div>

        {/* Drop zone */}
        <div
          className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-all ${
            dragOver
              ? 'border-brand-400 bg-brand-50'
              : file
              ? 'border-green-400 bg-green-50'
              : 'border-stone-200 hover:border-brand-300 hover:bg-stone-50'
          }`}
          onClick={() => fileRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          role="button"
          aria-label="Upload inventory file"
          tabIndex={0}
          onKeyDown={(e) => e.key === 'Enter' && fileRef.current?.click()}
        >
          <input
            ref={fileRef}
            type="file"
            accept=".csv,.xlsx,.xls"
            className="hidden"
            onChange={(e) => handleFile(e.target.files?.[0])}
          />
          {file ? (
            <>
              <span className="text-4xl block mb-2">✅</span>
              <p className="font-bold text-green-700 text-base sm:text-sm">{file.name}</p>
              <p className="text-sm sm:text-xs text-stone-500 mt-1">
                {(file.size / 1024).toFixed(1)} KB · Click to change
              </p>
            </>
          ) : (
            <>
              <span className="text-4xl block mb-2">📂</span>
              <p className="font-bold text-stone-700 text-base sm:text-sm">Drop your CSV / Excel file here</p>
              <p className="text-sm sm:text-xs text-stone-400 mt-1">or click to browse</p>
              <p className="text-sm sm:text-xs text-stone-300 mt-2">.csv · .xlsx · .xls</p>
            </>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-50 border border-red-200 rounded-xl px-4 py-3">
            <p className="text-red-600 text-sm font-semibold">⚠️ {error}</p>
          </div>
        )}

        {/* Upload button */}
        <button
          onClick={handleUpload}
          disabled={loading || !file}
          className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold py-3 rounded-xl transition-all text-sm shadow hover:shadow-md active:scale-95"
        >
          {loading ? '⏳ Uploading & Analysing…' : '🚀 Upload & Estimate Savings'}
        </button>

        {/* Results */}
        {result && (
          <div className="space-y-4">
            {/* Summary bar */}
            <div className="flex flex-wrap items-center gap-3 bg-white border border-stone-200 rounded-xl px-4 py-3">
              <span className="text-sm font-bold text-stone-700">
                ✅ {result.rows_saved} / {result.rows_parsed} rows saved
              </span>
              {result.errors.length > 0 && (
                <span className="text-sm sm:text-xs text-red-600 font-semibold">
                  ⚠️ {result.errors.length} error{result.errors.length > 1 ? 's' : ''}
                </span>
              )}
            </div>

            {/* Errors list */}
            {result.errors.length > 0 && (
              <div className="bg-red-50 border border-red-200 rounded-xl px-4 py-3 space-y-1">
                <p className="text-red-700 font-bold text-sm mb-2">Row Errors</p>
                {result.errors.map((e, i) => (
                  <p key={i} className="text-red-600 text-sm sm:text-xs font-mono">
                    {e}
                  </p>
                ))}
              </div>
            )}

            {/* Savings card */}
            <SavingsCard savings={result.waste_savings_estimate} />
          </div>
        )}

        {/* Column reference */}
        <details className="bg-stone-50 border border-stone-200 rounded-xl overflow-hidden">
          <summary className="px-4 py-3 cursor-pointer text-sm font-bold text-stone-700 select-none">
            📋 Required columns reference
          </summary>
          <div className="px-4 pb-4">
            <div className="overflow-x-auto">
              <table className="w-full text-sm sm:text-xs mt-3 border-collapse">
                <thead>
                  <tr className="bg-stone-100">
                    <th className="text-left px-3 py-2 rounded-tl font-bold text-stone-600">Column</th>
                    <th className="text-left px-3 py-2 font-bold text-stone-600">Required</th>
                    <th className="text-left px-3 py-2 rounded-tr font-bold text-stone-600">Description</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ['name',            '✅ Yes', 'Ingredient name (e.g. Chicken Breast)'],
                    ['unit',            '✅ Yes', 'Unit of measure (lbs, oz, fl oz, pcs, etc.)'],
                    ['current_stock',   '✅ Yes', 'Current quantity on hand'],
                    ['reorder_level',   '✅ Yes', 'Threshold for low-stock alert'],
                    ['avg_daily_usage', '✅ Yes', 'Average units consumed per day'],
                    ['unit_cost',       '⬜ No',  'Cost per unit in your currency (used in savings estimate)'],
                    ['supplier',        '⬜ No',  'Supplier / vendor name'],
                  ].map(([col, req, desc]) => (
                    <tr key={col} className="border-t border-stone-100">
                      <td className="px-3 py-2 font-mono text-brand-600 font-bold">{col}</td>
                      <td className="px-3 py-2 text-stone-600">{req}</td>
                      <td className="px-3 py-2 text-stone-500">{desc}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </details>
      </div>
    </div>
  );
}
