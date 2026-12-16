import { BrowserRouter, Route, Routes } from 'react-router-dom';
import CartDrawer from './components/CartDrawer';
import ChatbotWidget from './components/ChatbotWidget';
import Navbar from './components/Navbar';
import { AuthProvider } from './context/AuthContext';
import { CartProvider } from './context/CartContext';
import AdminDashboard from './pages/AdminDashboard';
import BudgetPlannerPage from './pages/BudgetPlannerPage';
import DeliveryDashboard from './pages/DeliveryDashboard';
import GroupOrderPage from './pages/GroupOrderPage';
import LoginPage from './pages/LoginPage';
import OrdersTrackingPage from './pages/OrdersTrackingPage';
import ProfilePage from './pages/ProfilePage';
import RestaurantDashboard from './pages/RestaurantDashboard';
import RewardsCommunityPage from './pages/RewardsCommunityPage';
import StudentHome from './pages/StudentHome';
import SurplusFoodPage from './pages/SurplusFoodPage';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <CartProvider>
          <div className="min-h-screen bg-slate-50">
            <Navbar />
            <main className="pb-16">
              <Routes>
                <Route path="/" element={<StudentHome />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/group-order" element={<GroupOrderPage />} />
                <Route path="/budget-planner" element={<BudgetPlannerPage />} />
                <Route path="/surplus" element={<SurplusFoodPage />} />
                <Route path="/orders" element={<OrdersTrackingPage />} />
                <Route path="/rewards" element={<RewardsCommunityPage />} />
                <Route path="/partner" element={<RestaurantDashboard />} />
                <Route path="/delivery" element={<DeliveryDashboard />} />
                <Route path="/admin" element={<AdminDashboard />} />
              </Routes>
            </main>
            <CartDrawer />
            <ChatbotWidget />
          </div>
        </CartProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
