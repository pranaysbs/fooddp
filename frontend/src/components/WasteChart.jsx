import React from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Tooltip,
  Legend,
} from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { Bar } from 'react-chartjs-2';
import { fromLbs, weightUnit } from '../utils/market';

ChartJS.register(ChartDataLabels);

ChartJS.register(CategoryScale, LinearScale, BarElement, Tooltip, Legend);

export default function WasteChart({ data }) {
  if (!data || data.length === 0) {
    return (
      <div className="flex items-center justify-center h-40 text-stone-400 text-sm font-semibold">
        No waste data available yet
      </div>
    );
  }

  // Handle both array of numbers and array of objects
  // Backend sends waste_lbs – use as is
  const isNumeric = typeof data[0] === 'number';
  const wasteValues = isNumeric
    ? data.map(v => parseFloat(fromLbs(v).toFixed(2)))
    : data.map(d => parseFloat(fromLbs(d.waste_lbs ?? 0).toFixed(2)));
  const labels = isNumeric 
    ? data.map((_, i) => `Day ${i + 1}`)
    : data.map(d => d.date);

  const chartData = {
    labels,
    datasets: [
      {
        label: `Waste (${weightUnit()})`,
        data: wasteValues,
        backgroundColor: 'rgba(249, 115, 22, 0.18)',
        borderColor: '#f97316',
        borderWidth: 2,
        borderRadius: 6,
        hoverBackgroundColor: 'rgba(249, 115, 22, 0.35)',
      },
    ],
  };

  const options = {
    responsive: true,
    plugins: {
      datalabels: {
        display: true,
        anchor: 'end',
        align: 'end',
        offset: 6,
        font: { size: 13, weight: 700, family: 'Inter' },
        color: '#f97316',
        formatter: value => `${value.toFixed(1)} ${weightUnit()}`,
      },
      legend: { display: false },
      tooltip: {
        backgroundColor: '#fff',
        titleColor: '#1c1917',
        bodyColor: '#57534e',
        borderColor: '#e7e5e4',
        borderWidth: 1,
        callbacks: { label: ctx => ` ${ctx.parsed.y.toFixed(1)} ${weightUnit()}` },
      },
    },
    scales: {
      x: {
        ticks: { color: '#a8a29e', maxRotation: 45, font: { size: 12, weight: 500, family: 'Inter' } },
        grid: { display: false },
      },
      y: {
        ticks: { color: '#a8a29e', font: { size: 12, weight: 500, family: 'Inter' } },
        grid: { color: '#f5f5f4', drawBorder: false },
        beginAtZero: true,
      },
    },
  };

  return <Bar data={chartData} options={options} />;
}
