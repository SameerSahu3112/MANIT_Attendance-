import React from 'react'
import ReactDOM from 'react-dom/client'
import App, { type Page } from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App initialPage={document.getElementById('root')?.dataset.page as Page | undefined} />
  </React.StrictMode>,
)
