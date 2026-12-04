/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/**/*.{html,ts,scss}'],
  theme: {
    extend: {
      colors: {
        // Paleta IMPORCON (Azul y Verde Agua)
        'warm-white':  '#F8FAFC', 
        'brand-dark':  '#0B1120', 
        'brand-primary':'#2563EB', 
        'brand-accent': '#06B6D4', 
        'brand-highlight': '#38BDF8', 
        'brand-success': '#10B981', 
        'brand-slate': '#0F172A',
        // Acentos cálidos para la marca
        'brand-coral': '#FB7185',
        'brand-amber': '#F59E0B',
      },
      fontFamily: {
        inter:  ['Inter', 'sans-serif'],
        space:  ['"Space Grotesk"', 'sans-serif'],
      },
      keyframes: {
        'fade-in-up': {
          '0%': { opacity: '0', transform: 'translateY(20px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'pulse-slow': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.8' },
        },
        'text-shimmer': {
          '0%':   { backgroundPosition: '200% center' },
          '100%': { backgroundPosition: '-200% center' },
        },
        'scan-line': {
          '0%':   { top: '-4px',  opacity: '0' },
          '4%':   {               opacity: '1' },
          '88%':  {               opacity: '1' },
          '94%':  { top: '100%', opacity: '0' },
          '100%': { top: '-4px', opacity: '0' },
        },
      },
      animation: {
        'fade-in-up': 'fade-in-up 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'fade-in-up-delay': 'fade-in-up 0.8s cubic-bezier(0.16, 1, 0.3, 1) 0.2s forwards',
        'fade-in': 'fade-in 1s ease-out forwards',
        'pulse-slow': 'pulse-slow 4s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'text-shimmer': 'text-shimmer 5s linear infinite',
        'scan-line':    'scan-line 3.4s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
