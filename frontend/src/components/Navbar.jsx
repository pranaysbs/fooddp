import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, NavLink } from 'react-router-dom';
import {
  LayoutDashboard, TrendingUp, Package, History,
  LogOut, Menu as MenuIcon, X, User, Plug,
  Upload, Trash2, DollarSign, ShoppingCart, ClipboardList, BookOpen, Users, Zap, CreditCard, ChevronDown, Building2, Settings,
} from 'lucide-react';
import { api } from '../api/api';
import { useAuth } from '../context/AuthContext';

export default function Navbar() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);

  const handleLogout = async () => {
    logout(); // revokes the refresh token server-side
    navigate('/login');
  };

  const navItems = [
    { name: 'Today',      path: '/store',      Icon: LayoutDashboard, activeCls: 'bg-brand-500 text-white shadow-sm' },
    ...(['owner', 'admin'].includes(user?.role) ? [{ name: 'HQ', path: '/hq', Icon: Building2, activeCls: 'bg-slate-800 text-white shadow-sm' }] : []),
    { name: 'Forecast',   path: '/forecast',   Icon: TrendingUp,      activeCls: 'bg-green-600 text-white shadow-sm' },
    { name: 'Prep',       path: '/prep',       Icon: ClipboardList,   activeCls: 'bg-orange-500 text-white shadow-sm' },
    { name: 'Inventory',  path: '/inventory',  Icon: Package,         activeCls: 'bg-yellow-500 text-white shadow-sm' },
    { name: 'Purchasing', path: '/purchasing', Icon: ShoppingCart,    activeCls: 'bg-purple-500 text-white shadow-sm' },
    { name: 'Waste',      path: '/waste',      Icon: Trash2,          activeCls: 'bg-red-500 text-white shadow-sm' },
    { name: 'ROI',        path: '/roi',        Icon: DollarSign,      activeCls: 'bg-emerald-600 text-white shadow-sm' },
  ];
  const moreItems = [
    { name: 'Recipes',       path: '/recipes',      Icon: BookOpen },
    { name: 'Stock & deliveries', path: '/stock',   Icon: Package },
    { name: 'Settings & team', path: '/settings',   Icon: Settings },
    { name: 'Classic dashboard', path: '/dashboard', Icon: LayoutDashboard },
    ...(user?.is_platform_admin ? [{ name: 'Confirm payments (staff)', path: '/admin/payments', Icon: CreditCard }] : []),
    { name: 'Import data',   path: '/import',       Icon: Upload },
    { name: 'Integrations',  path: '/integrations', Icon: Plug },
    { name: 'Covers forecast (legacy)', path: '/predictions', Icon: Users },
    { name: 'Quick entry',   path: '/quick-entry',  Icon: Zap },
    { name: 'History',       path: '/history',      Icon: History },
    { name: 'Plans & billing', path: '/plans',      Icon: CreditCard },
  ];
  const [moreOpen, setMoreOpen] = useState(false);
  const location = useLocation();
  const moreRef = useRef(null);

  // Close menus when the page changes, on Escape, and when clicking outside "More"
  useEffect(() => { setOpen(false); setMoreOpen(false); }, [location.pathname]);
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') { setOpen(false); setMoreOpen(false); } };
    const onClick = (e) => { if (moreRef.current && !moreRef.current.contains(e.target)) setMoreOpen(false); };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onClick);
    return () => { document.removeEventListener('keydown', onKey); document.removeEventListener('mousedown', onClick); };
  }, []);

  const firstName = (user?.full_name || '').split(' ')[0] || 'Account';

  return (
    // Full link bar only from 1280px (xl); phones and tablets use the menu button.
    <nav className="bg-white border-b border-stone-200 px-4 sm:px-6 py-3 sticky top-0 z-50 shadow-sm">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-3">

        {/* Logo */}
        <button 
          onClick={() => navigate('/store')}
          className="flex items-center gap-2 flex-shrink-0 hover:opacity-80 transition-opacity"
        >
          <img 
            src="/foodsavo.png" 
            alt="FoodSavo Logo" 
            className="h-8 w-auto object-contain"
          />
        </button>

        {/* Desktop nav (≥1280px) */}
        <div className="hidden xl:flex items-center gap-0.5 flex-1 justify-center min-w-0">
          {navItems.map(({ name, path, Icon, activeCls }) => (
            <NavLink
              key={path}
              to={path}
              className={({ isActive }) =>
                `px-3 py-2 rounded-full text-sm font-semibold transition-all flex items-center gap-1.5 whitespace-nowrap ${
                  isActive ? activeCls : 'text-stone-600 hover:text-stone-900 hover:bg-stone-100'
                }`
              }
            >
              <Icon className="w-4 h-4 flex-shrink-0" />
              <span>{name}</span>
            </NavLink>
          ))}
          <div className="relative" ref={moreRef}>
            <button onClick={() => setMoreOpen(o => !o)} aria-expanded={moreOpen} aria-haspopup="menu"
              className="px-3 py-2 rounded-full text-sm font-semibold text-stone-600 hover:text-stone-900 hover:bg-stone-100 flex items-center gap-1 whitespace-nowrap">
              More <ChevronDown className="w-4 h-4" />
            </button>
            {moreOpen && (
              <div role="menu" className="absolute right-0 mt-2 w-60 bg-white border border-stone-200 rounded-xl shadow-lg py-1 z-50">
                {moreItems.map(({ name, path, Icon }) => (
                  <NavLink key={path} to={path} role="menuitem" onClick={() => setMoreOpen(false)}
                    className={({ isActive }) => `flex items-center gap-2 px-4 py-2.5 text-sm font-semibold ${isActive ? 'bg-stone-100 text-stone-900' : 'text-stone-600 hover:bg-stone-50'}`}>
                    <Icon className="w-4 h-4" /> {name}
                  </NavLink>
                ))}
              </div>
            )}
          </div>
        </div>
        {/* Right: user + logout (desktop) */}
        <div className="hidden xl:flex items-center gap-3 flex-shrink-0">
          {user && (
            <span className="flex items-center gap-1.5 text-sm text-stone-500 font-medium max-w-[9rem]" title={user.full_name || ''}>
              <User className="w-3.5 h-3.5 flex-shrink-0" />
              <span className="truncate">{firstName}</span>
            </span>
          )}
          <button
            onClick={handleLogout}
            className="flex items-center gap-1.5 text-sm text-stone-500 hover:text-stone-900 font-semibold transition-colors flex-shrink-0"
          >
            <LogOut className="w-4 h-4" />
            <span>Logout</span>
          </button>
        </div>

        {/* Phones & tablets: current page + menu button */}
        <div className="flex xl:hidden items-center gap-2 min-w-0">
          {user && <span className="hidden sm:inline text-sm text-stone-500 font-medium truncate max-w-[10rem]">{firstName}</span>}
          <button
            className="flex items-center gap-2 border border-stone-200 rounded-xl px-3 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50 flex-shrink-0"
            onClick={() => setOpen(o => !o)}
            aria-label="Toggle menu"
            aria-expanded={open}
          >
            {open ? <X className="w-5 h-5" /> : <MenuIcon className="w-5 h-5" />}
            <span className="hidden sm:inline">Menu</span>
          </button>
        </div>
      </div>

      {/* Phone & tablet menu: 1 column on phones, 2 on small tablets, 3 on large tablets */}
      {open && (
        <div className="xl:hidden max-w-7xl mx-auto mt-3 pt-3 pb-2 border-t border-stone-100 max-h-[calc(100vh-5rem)] overflow-y-auto">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-1.5 sm:gap-2">
            {[...navItems, ...moreItems.map(i => ({ ...i, activeCls: 'bg-stone-800 text-white' }))].map(({ name, path, Icon, activeCls }) => (
              <NavLink
                key={path}
                to={path}
                className={({ isActive }) =>
                  `px-4 py-3 rounded-xl text-base font-semibold transition-all flex items-center gap-3 ${
                    isActive ? activeCls : 'text-stone-700 bg-stone-50 sm:bg-white sm:border sm:border-stone-200 hover:bg-stone-100'
                  }`
                }
              >
                <Icon className="w-5 h-5 flex-shrink-0" />
                <span className="truncate">{name}</span>
              </NavLink>
            ))}
          </div>
          <button
            onClick={handleLogout}
            className="w-full sm:w-auto mt-3 px-4 py-3 text-base font-semibold text-stone-600 hover:bg-stone-100 rounded-xl flex items-center gap-2"
          >
            <LogOut className="w-5 h-5" />
            Logout
          </button>
        </div>
      )}
    </nav>
  );
}
