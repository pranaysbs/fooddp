/**
 * Content for the India landing page (/in). It starts from the US content and changes only what differs:
 * rupee prices, kilograms, Indian festivals, how customers pay (UPI) and how sales get in (report import).
 * Nothing here is an outcome claim or an invented customer number.
 */
const rupees = (n) => `₹${Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: Number.isInteger(n) ? 0 : 2 })}`;

const swapFaq = (faqs, q, patch) => faqs.map((f) => (f.q === q ? { ...f, ...patch } : f));

export function indiaContent(base) {
  const howItWorks = base.howItWorks.map((s) => (s.title === 'Prepare'
    ? { ...s, desc: 'Set prep quantities in kg, g and litres, check ingredients, and plan team coverage.' } : s));

  const featuresBefore = base.featuresBefore.map((f) => {
    if (f.title === 'Demand Forecasting') return { ...f, desc: 'Sales history, weekdays, festivals such as Diwali and Holi, and recent trends, per menu item.' };
    if (f.title === 'Prep Planning') return { ...f, desc: 'Exact quantities per dish in kg, g and litres, ready before service.' };
    return f;
  });

  const capabilities = base.capabilities.map((c) => (c.label === 'Ingredients from recipes'
    ? { ...c, desc: 'Servings × your recipes, with yield and trim loss, converted between kg, g, litres, ml and pieces.' } : c));

  const integrations = [
    {
      icon: '📂', title: 'Import from your billing software', badge: 'Works Now', badgeColor: 'bg-blue-100 text-blue-700',
      desc: 'Export an item-sales report (CSV or Excel) from your POS or billing system and upload it. FoodSavo maps the columns for you.',
      cta: 'Upload Data',
    },
    ...base.integrations.filter((i) => i.title !== 'Connect Your POS' && i.title !== 'Upload CSV or Excel'),
  ];

  const pricing = [
    {
      ...base.pricing[0], price: rupees(999), annualPrice: rupees(832.5),
      annualNote: `${rupees(9990)} per location per year, billed annually`,
      features: base.pricing[0].features.map((f) => (f === 'Daily prep lists in lbs & oz' ? 'Daily prep lists in kg, g and litres' : f)),
    },
    {
      ...base.pricing[1], price: rupees(1999), annualPrice: rupees(1665.83),
      annualNote: `${rupees(19990)} per location per year, billed annually`,
      features: base.pricing[1].features.filter((f) => f !== 'Square POS sync'),
    },
    { ...base.pricing[2], target: 'Large restaurant chains' },
  ];

  let faqs = base.faqs;
  faqs = swapFaq(faqs, 'What units does FoodSavo use?', {
    a: 'Indian units by default: kilograms, grams, litres and millilitres, with prices in rupees (₹). Recipes can also use pieces, and other units convert automatically.',
  });
  faqs = swapFaq(faqs, 'Which POS systems work with FoodSavo?', {
    a: 'FoodSavo reads item-sales reports. Export one from any billing or POS software that can produce a CSV or Excel file and upload it: FoodSavo maps the columns for you. Direct POS sync is not available in India yet.',
  });
  faqs = swapFaq(faqs, 'How do I pay?', {
    a: 'By UPI. Choose a plan, pay the amount shown to our UPI ID with the reference in the note, and enter the 12-digit UPI reference (UTR) from your receipt. We confirm it and email you, usually within one business day.',
  });
  faqs = swapFaq(faqs, 'How does the demand forecast work?', {
    a: 'It learns each menu item’s pattern from your sales history (weekdays, Indian holidays and festivals, recent trends) and predicts units for each day and daypart. It also checks itself against your past sales and only uses the advanced model when it beats a simple same-day-last-week estimate.',
  });
  faqs = [
    ...faqs.slice(0, 1),
    {
      q: 'Do I have to type in my whole menu?',
      a: 'No. Pick your dishes from a list of popular Indian dishes (biryani, dosa, paneer curries, thali, chai and more). FoodSavo adds each one with a typical recipe in grams and millilitres. Prices and amounts are suggestions that you can change to match your kitchen.',
    },
    ...faqs.slice(1),
  ];

  return {
    howItWorks, featuresBefore, capabilities, integrations, pricing, faqs,
    logos: ['Item-sales report import', 'CSV / Excel from any billing software', 'Start manually, no POS needed'],
    posStrip: ['Any billing software (CSV / Excel)', 'Start manually'],
    posLine: 'No special hardware. Works from the sales report your billing software already produces:',
    tagline: 'Kitchen intelligence for restaurants, cloud kitchens and chains in India.',
    footer: '🍽 FoodSavo · Kitchen Intelligence for Restaurants in India',
    pricingNote: 'Prices in Indian rupees (₹), per location. Annual billing = 2 months free. Paid by UPI. 14-day free trial, no card needed.',
    sampleVenue: 'Indiranagar Kitchen',
    sampleDate: 'Mon, 23 Oct',
    previewStats: [
      { label: 'Plates Forecasted', value: '312', sub: 'Today' },
      { label: 'Forecast Accuracy', value: '91%', sub: '30-day avg' },
      { label: 'Waste Saved', value: '8 kg', sub: 'vs last week' },
      { label: 'Projected Margin', value: '₹38,400', sub: 'Today' },
    ],
    prepRows: [
      { item: 'Chicken Biryani', qty: '18 kg rice', status: 'On track', ok: true },
      { item: 'Paneer Butter Masala', qty: '9 kg paneer', status: 'Alert ↑', ok: false },
      { item: 'Masala Dosa', qty: '24 kg batter', status: 'On track', ok: true },
    ],
    topPrep: [
      { name: 'Chicken Biryani', qty: '18 kg', ok: true },
      { name: 'Paneer Butter Masala', qty: '9 kg', ok: false },
      { name: 'Masala Dosa', qty: '24 kg', ok: true },
    ],
    topPrepStats: [
      { label: 'Expected Demand', value: '+12%', sub: 'vs typical Monday', bg: 'bg-brand-50', color: 'text-brand-600' },
      { label: 'Plan Reliability', value: '91%', sub: 'Good shape', bg: 'bg-green-50', color: 'text-green-700' },
      { label: 'Projected Margin', value: '₹38,400', sub: 'Today', bg: 'bg-stone-50', color: 'text-stone-900' },
    ],
    // Unsplash photos (Unsplash License: free to use, no attribution required)
    heroPhotos: [
      ['photo-1589302168068-964664d93dc0', 'Chicken biryani'],
      ['photo-1668236543090-82eba5ee5976', 'Masala dosa with sambar and chutneys'],
      ['photo-1631452180519-c014fe946bc7', 'Paneer butter masala'],
      ['photo-1720875733075-fd8494df7908', 'Glasses of masala chai'],
    ],
    heroBadge: 'Built for Indian kitchens',
  };
}
