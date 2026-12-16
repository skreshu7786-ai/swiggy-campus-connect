import { createContext, useContext, useEffect, useState } from 'react';
import { apiRequest } from '../api/client';
import { useAuth } from './AuthContext';

const CartContext = createContext(null);

export function CartProvider({ children }) {
  const { user } = useAuth();
  const [items, setItems] = useState([]);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const syncRemote = async (nextItems) => {
    if (!user) return;
    try {
      await apiRequest('/orders/cart', {
        method: 'PUT',
        body: JSON.stringify({
          restaurant_id: nextItems[0]?.restaurant_id || null,
          items: nextItems.map((i) =>
            i.isSurplus
              ? { surplus_item_id: i.id, quantity: i.quantity }
              : { menu_item_id: i.id, quantity: i.quantity }
          ),
        }),
      });
    } catch {
      // ignore offline cart sync errors
    }
  };

  useEffect(() => {
    if (!user) return;
    apiRequest('/orders/cart')
      .then((data) => {
        if (data.items?.length > 0 && items.length === 0) {
          setItems(data.items);
        }
      })
      .catch(() => {});
  }, [user?.id]);

  const addItem = (item, isSurplus = false) => {
    setItems((prev) => {
      let next;
      const key = `${isSurplus ? 's' : 'm'}-${item.id}`;
      if (prev.length > 0 && prev[0].restaurant_id !== item.restaurant_id) {
        next = [
          {
            key,
            id: item.id,
            isSurplus,
            name: item.title || item.name,
            price: isSurplus ? item.discounted_price : item.price,
            restaurant_id: item.restaurant_id,
            restaurant_name: item.restaurant_name,
            quantity: 1,
          },
        ];
      } else {
        const existing = prev.find((p) => p.key === key);
        if (existing) {
          next = prev.map((p) =>
            p.key === key ? { ...p, quantity: p.quantity + 1 } : p
          );
        } else {
          next = [
            ...prev,
            {
              key,
              id: item.id,
              isSurplus,
              name: item.title || item.name,
              price: isSurplus ? item.discounted_price : item.price,
              restaurant_id: item.restaurant_id,
              restaurant_name: item.restaurant_name,
              quantity: 1,
            },
          ];
        }
      }
      syncRemote(next);
      return next;
    });
    setDrawerOpen(true);
  };

  const updateQty = (key, delta) => {
    setItems((prev) => {
      const next = prev
        .map((p) => (p.key === key ? { ...p, quantity: p.quantity + delta } : p))
        .filter((p) => p.quantity > 0);
      syncRemote(next);
      return next;
    });
  };

  const clearCart = () => {
    setItems([]);
    if (user) {
      apiRequest('/orders/cart', { method: 'DELETE' }).catch(() => {});
    }
  };

  const subtotal = items.reduce((sum, i) => sum + i.price * i.quantity, 0);
  const totalCount = items.reduce((sum, i) => sum + i.quantity, 0);

  return (
    <CartContext.Provider
      value={{
        items,
        subtotal,
        totalCount,
        drawerOpen,
        setDrawerOpen,
        addItem,
        updateQty,
        clearCart,
      }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart() {
  return useContext(CartContext);
}
