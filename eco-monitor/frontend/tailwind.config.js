/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        forest: { 950: '#0b2e22', 900: '#0f3d2e', 800: '#14503c', 700: '#1b6b4f' },
        leaf: { 50: '#f3f9f4', 100: '#e3f1e6', 200: '#c8e4cf', 500: '#2f9e5f', 600: '#1f8a4c', 700: '#176f3d' },
      },
    },
  },
  plugins: [],
}
