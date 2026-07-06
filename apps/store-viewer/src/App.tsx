import { Routes, Route } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import DocumentDetail from './pages/DocumentDetail'
import Search from './pages/Search'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/documents/:docId" element={<DocumentDetail />} />
      <Route path="/search" element={<Search />} />
    </Routes>
  )
}

export default App
