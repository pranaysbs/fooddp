import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft, RefreshCw, ShieldCheck, Clock,
  AlertCircle, CheckCircle, XCircle, Mail, HelpCircle,
} from 'lucide-react';

export default function Refund() {
  const navigate = useNavigate();
  const LAST_UPDATED = 'October 25, 2026';
  const CONTACT_EMAIL = 'support@foodsavo.com';

  const Section = ({ icon: Icon, iconColor = 'text-brand-500', title, children }) => (
    <section className="mb-10">
      <div className="flex items-center gap-3 mb-4">
        <div className={`p-2 rounded-xl bg-stone-100 ${iconColor}`}>
          <Icon className="w-5 h-5" />
        </div>
        <h2 className="text-xl font-black text-stone-900">{title}</h2>
      </div>
      {children}
    </section>
  );

  const Item = ({ icon: Icon, color, title, desc }) => (
    <div className="flex items-start gap-3 p-4 bg-stone-50 rounded-xl border border-stone-100 mb-3">
      <Icon className={`w-5 h-5 mt-0.5 flex-shrink-0 ${color}`} />
      <div>
        <p className="font-bold text-stone-800 text-sm">{title}</p>
        {desc && <p className="text-stone-500 text-sm mt-0.5">{desc}</p>}
      </div>
    </div>
  );

  return (
    <div
      className="min-h-screen"
      style={{ fontFamily: "Inter, 'Inter Fallback', system-ui, sans-serif", background: '#fafaf9' }}
    >
      {/* Navbar */}
      <nav className="bg-white/90 backdrop-blur-sm border-b border-stone-100 px-6 py-4 sticky top-0 z-50 shadow-sm">
        <div className="max-w-4xl mx-auto flex items-center justify-between">
          <button onClick={() => navigate('/')} className="flex items-center gap-2.5 group">
            <img 
              src="/foodsavo.png" 
              alt="FoodSavo" 
              className="h-9 w-auto object-contain"
            />
          </button>
          <button
            onClick={() => navigate(-1)}
            className="flex items-center gap-1.5 text-sm text-stone-600 hover:text-stone-900 font-semibold transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            Back
          </button>
        </div>
      </nav>

      <main className="max-w-4xl mx-auto px-4 py-12">
        {/* Hero */}
        <div className="text-center mb-12">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-brand-500 rounded-2xl mb-6 shadow-lg">
            <RefreshCw className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-4xl font-black text-stone-900 mb-4" style={{ letterSpacing: '-0.02em' }}>
            Refund Policy
          </h1>
          <p className="text-stone-500 text-lg max-w-xl mx-auto">
            We stand behind FoodSavo. If it's not working for you, we make it right.
          </p>
          <p className="text-stone-400 text-sm mt-3 flex items-center justify-center gap-1.5">
            <Clock className="w-3.5 h-3.5" />
            Last updated: {LAST_UPDATED}
          </p>
        </div>

        <div className="bg-white rounded-3xl border border-stone-200 shadow-sm p-8 md:p-12">

          {/* 14-day guarantee */}
          <div className="mb-10 p-6 bg-green-50 border border-green-200 rounded-2xl">
            <div className="flex items-start gap-4">
              <ShieldCheck className="w-8 h-8 text-green-600 flex-shrink-0 mt-0.5" />
              <div>
                <h2 className="text-lg font-black text-green-800 mb-1">14-Day Money-Back Guarantee</h2>
                <p className="text-green-700 text-sm leading-relaxed">
                  Every new FoodSavo subscription starts with a 14-day free trial. If you upgrade to a paid plan and
                  are not satisfied within 14 days of your first charge, contact us for a full refund — no questions asked.
                </p>
              </div>
            </div>
          </div>

          {/* Eligible */}
          <Section icon={CheckCircle} iconColor="text-green-600" title="Eligible for a Refund">
            <Item
              icon={CheckCircle} color="text-green-500"
              title="Charged within the last 14 days"
              desc="Your first payment was made within the past 14 calendar days."
            />
            <Item
              icon={CheckCircle} color="text-green-500"
              title="Service disruption over 24 hours"
              desc="We experienced an outage or bug that prevented you from using the platform for more than 24 consecutive hours during your billing period."
            />
            <Item
              icon={CheckCircle} color="text-green-500"
              title="Duplicate charge"
              desc="You were accidentally charged more than once for the same billing period."
            />
            <Item
              icon={CheckCircle} color="text-green-500"
              title="Unauthorized charge"
              desc="A charge was made to your account without your authorization. Please also contact your bank."
            />
          </Section>

          {/* Not eligible */}
          <Section icon={XCircle} iconColor="text-red-500" title="Not Eligible for a Refund">
            <Item
              icon={XCircle} color="text-red-400"
              title="Requests after 14 days"
              desc="Refund requests made more than 14 days after the billing date are generally not accepted."
            />
            <Item
              icon={XCircle} color="text-red-400"
              title="Partial-month usage"
              desc="We do not prorate or refund partial months when you cancel mid-cycle. Your access continues until the end of the paid period."
            />
            <Item
              icon={XCircle} color="text-red-400"
              title="Free trial period"
              desc="No charges are made during the trial — there is nothing to refund."
            />
            <Item
              icon={XCircle} color="text-red-400"
              title="Downgrade requests"
              desc="Switching to a lower-tier plan takes effect at the next billing cycle; no credit is issued for unused higher-tier time."
            />
          </Section>

          {/* How to request */}
          <Section icon={Mail} iconColor="text-brand-500" title="How to Request a Refund">
            <ol className="space-y-3 text-stone-700 text-sm leading-relaxed list-none">
              {[
                { n: '01', text: `Email us at ${CONTACT_EMAIL} with the subject line "Refund Request".` },
                { n: '02', text: 'Include your registered email address, organization name, and the reason for the request.' },
                { n: '03', text: 'We will acknowledge your request within 1 business day.' },
                { n: '04', text: 'Approved refunds are processed within 5–10 business days to the original payment method.' },
              ].map(({ n, text }) => (
                <li key={n} className="flex items-start gap-3">
                  <span className="w-7 h-7 rounded-full bg-brand-100 text-brand-600 font-black text-xs flex items-center justify-center flex-shrink-0 mt-0.5">
                    {n}
                  </span>
                  <span>{text}</span>
                </li>
              ))}
            </ol>
          </Section>

          {/* Cancellation */}
          <Section icon={AlertCircle} iconColor="text-amber-500" title="Cancellation vs. Refund">
            <p className="text-stone-600 text-sm leading-relaxed mb-3">
              Cancelling your subscription stops future charges. It does <strong>not</strong> automatically trigger a
              refund for the current billing period. If you believe you qualify for a refund, please follow the steps
              above in addition to cancelling.
            </p>
            <p className="text-stone-600 text-sm leading-relaxed">
              You can cancel at any time from your account settings. Access continues until the end of your paid period.
            </p>
          </Section>

          {/* Annual plans */}
          <Section icon={HelpCircle} iconColor="text-purple-500" title="Annual Plan Refunds">
            <p className="text-stone-600 text-sm leading-relaxed">
              For annual subscriptions, refund requests within the first 14 days of the initial charge will receive a
              full refund. Requests made between 14 days and 30 days will be reviewed on a case-by-case basis.
              Beyond 30 days, we may offer prorated account credit valid toward a future subscription cycle.
            </p>
          </Section>

          {/* Contact */}
          <div className="mt-8 p-6 bg-brand-50 border border-brand-100 rounded-2xl">
            <div className="flex items-start gap-4">
              <Mail className="w-6 h-6 text-brand-500 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-black text-stone-900 mb-1">Still have questions?</p>
                <p className="text-stone-600 text-sm mb-2">
                  Our support team is happy to help. Expect a response within 1 business day.
                </p>
                <a
                  href={`mailto:${CONTACT_EMAIL}`}
                  className="inline-flex items-center gap-1.5 text-brand-500 hover:text-brand-600 font-bold text-sm transition-colors"
                >
                  <Mail className="w-4 h-4" />
                  {CONTACT_EMAIL}
                </a>
              </div>
            </div>
          </div>

        </div>

        {/* Footer links */}
        <div className="flex items-center justify-center gap-6 mt-8 flex-wrap">
          {[
            { label: 'Privacy Policy', path: '/privacy' },
            { label: 'Terms of Service', path: '/terms' },
            { label: 'Cookie Policy', path: '/cookies' },
          ].map(({ label, path }) => (
            <button
              key={path}
              onClick={() => navigate(path)}
              className="text-sm text-stone-400 hover:text-brand-500 font-medium transition-colors"
            >
              {label}
            </button>
          ))}
        </div>
      </main>
    </div>
  );
}
