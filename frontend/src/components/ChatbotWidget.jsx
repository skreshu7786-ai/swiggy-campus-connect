import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bot, MessageCircle, Send, Sparkles, X } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

const QUICK_PROMPTS = [
  'Find meals under ₹100',
  'Suggest affordable vegetarian food',
  'Which restaurants deliver to my hostel?',
  'Plan a ₹150 daily budget',
  'Create a group order for 5 friends',
];

export default function ChatbotWidget() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    {
      sender: 'bot',
      text: 'Hi! I am your Swiggy Campus Food Assistant. Ask me for meals under ₹100, veg options, hostel delivery points, offers, or a ₹150 daily meal plan!',
      items: [],
    },
  ]);

  const { selectedCollegeId } = useAuth();
  const { addItem } = useCart();
  const navigate = useNavigate();

  const sendMessage = async (textOverride) => {
    const query = (textOverride ?? input).trim();
    if (!query) return;
    setInput('');
    setMessages((prev) => [...prev, { sender: 'user', text: query, items: [] }]);
    setLoading(true);
    try {
      const data = await apiRequest('/ai/chatbot', {
        method: 'POST',
        body: JSON.stringify({ message: query, college_id: selectedCollegeId }),
      });
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          text: data.reply,
          items: data.items || [],
          route: data.suggested_route,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { sender: 'bot', text: `Sorry, I hit an error: ${err.message}`, items: [] },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-40">
      {open ? (
        <div className="flex h-[500px] w-[360px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
          <div className="flex items-center justify-between bg-campus-900 px-4 py-3 text-white">
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-swiggy-500">
                <Bot className="h-4 w-4" />
              </div>
              <div>
                <p className="text-xs font-bold">Campus Food Assistant</p>
                <p className="text-[10px] text-slate-300">Live Menu & Offer Grounded AI</p>
              </div>
            </div>
            <button onClick={() => setOpen(false)} className="rounded p-1 hover:bg-white/10">
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="flex gap-1.5 overflow-x-auto border-b border-slate-100 bg-slate-50 px-3 py-2">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                onClick={() => sendMessage(q)}
                className="whitespace-nowrap rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-swiggy-500 hover:text-swiggy-600"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto p-3">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${m.sender === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-xs leading-relaxed ${
                    m.sender === 'user'
                      ? 'bg-swiggy-500 text-white'
                      : 'bg-slate-100 text-slate-800'
                  }`}
                >
                  {m.text}
                </div>

                {m.items?.length > 0 && (
                  <div className="mt-1.5 w-[88%] space-y-1.5">
                    {m.items.map((item, i) => (
                      <div
                        key={i}
                        className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-[11px]"
                      >
                        <div>
                          <p className="font-semibold text-slate-800">{item.name}</p>
                          <p className="text-slate-500">
                            ₹{item.price} • {item.restaurant_name}
                          </p>
                        </div>
                        <button
                          onClick={() => addItem(item)}
                          className="rounded-lg bg-swiggy-50 px-2 py-1 font-bold text-swiggy-700 hover:bg-swiggy-100"
                        >
                          + Add
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {m.route && m.route !== '/' && (
                  <button
                    onClick={() => {
                      setOpen(false);
                      navigate(m.route);
                    }}
                    className="mt-1 flex items-center gap-1 text-[11px] font-semibold text-swiggy-600 hover:underline"
                  >
                    <Sparkles className="h-3 w-3" />
                    Open {m.route.replace('/', '')}
                  </button>
                )}
              </div>
            ))}
            {loading && <p className="text-xs text-slate-400">Checking live campus menus...</p>}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 border-t border-slate-200 p-2.5"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about ₹79 meals, offers, hostels..."
              className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-swiggy-500"
            />
            <button
              type="submit"
              disabled={loading}
              className="flex h-8 w-8 items-center justify-center rounded-xl bg-swiggy-500 text-white hover:bg-swiggy-600"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      ) : (
        <button
          onClick={() => setOpen(true)}
          className="flex items-center gap-2 rounded-full bg-campus-900 px-4 py-3 text-xs font-bold text-white shadow-xl hover:bg-swiggy-600"
        >
          <MessageCircle className="h-4 w-4 text-swiggy-500" />
          Campus AI Chat
        </button>
      )}
    </div>
  );
}
