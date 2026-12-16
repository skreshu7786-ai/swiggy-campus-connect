import { useEffect, useState } from 'react';
import { Award, Flag, Gift, Heart, MessageSquare, Star, Trophy } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function RewardsCommunityPage() {
  const { user, selectedCollegeId, refreshMe } = useAuth();
  const [rewards, setRewards] = useState(null);
  const [leaderboard, setLeaderboard] = useState([]);
  const [posts, setPosts] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [restaurants, setRestaurants] = useState([]);

  const [postTitle, setPostTitle] = useState('');
  const [postContent, setPostContent] = useState('');
  const [postCategory, setPostCategory] = useState('deal_alert');
  const [commentText, setCommentText] = useState({});

  const [revRestId, setRevRestId] = useState('');
  const [revRating, setRevRating] = useState(5);
  const [revDish, setRevDish] = useState('');
  const [revComment, setRevComment] = useState('');
  const [msg, setMsg] = useState('');

  const loadData = async () => {
    try {
      const [lb, psts, revs, rests] = await Promise.all([
        apiRequest(`/rewards/leaderboard?college_id=${selectedCollegeId || ''}`),
        apiRequest(`/campus/community?college_id=${selectedCollegeId || ''}`),
        apiRequest('/campus/reviews'),
        apiRequest(`/catalog/restaurants?college_id=${selectedCollegeId || ''}`),
      ]);
      setLeaderboard(lb);
      setPosts(psts);
      setReviews(revs);
      setRestaurants(rests);
      if (rests.length > 0 && !revRestId) setRevRestId(String(rests[0].id));

      if (user) {
        const rew = await apiRequest('/rewards/summary');
        setRewards(rew);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadData();
  }, [user, selectedCollegeId]);

  const handleClaim = async (challengeId) => {
    try {
      const res = await apiRequest(`/rewards/challenges/${challengeId}/claim`, { method: 'POST' });
      setMsg(res.message);
      await refreshMe();
      await loadData();
    } catch (err) {
      setMsg(err.message);
    }
  };

  const handleRedeem = async (couponId) => {
    try {
      const res = await apiRequest(`/rewards/redeem/${couponId}`, { method: 'POST' });
      setMsg(res.message);
      await refreshMe();
      await loadData();
    } catch (err) {
      setMsg(err.message);
    }
  };

  const handlePost = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/campus/community', {
        method: 'POST',
        body: JSON.stringify({
          college_id: selectedCollegeId || 1,
          title: postTitle,
          content: postContent,
          category: postCategory,
        }),
      });
      setPostTitle('');
      setPostContent('');
      await loadData();
    } catch (err) {
      setMsg(err.message);
    }
  };

  const handleLike = async (postId) => {
    try {
      await apiRequest(`/campus/community/${postId}/like`, { method: 'POST' });
      await loadData();
    } catch (err) {
      setMsg(err.message);
    }
  };

  const handleComment = async (postId) => {
    const text = (commentText[postId] || '').trim();
    if (!text) return;
    try {
      await apiRequest(`/campus/community/${postId}/comments`, {
        method: 'POST',
        body: JSON.stringify({ content: text }),
      });
      setCommentText((prev) => ({ ...prev, [postId]: '' }));
      await loadData();
    } catch (err) {
      setMsg(err.message);
    }
  };

  const handleReportPost = async (postId) => {
    try {
      await apiRequest('/campus/reports', {
        method: 'POST',
        body: JSON.stringify({ post_id: postId, reason: 'Inappropriate or spam content' }),
      });
      setMsg('Post reported to campus moderators.');
    } catch (err) {
      setMsg(err.message);
    }
  };

  const handleReview = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/campus/reviews', {
        method: 'POST',
        body: JSON.stringify({
          restaurant_id: Number(revRestId),
          rating: Number(revRating),
          recommended_dish: revDish,
          comment: revComment,
        }),
      });
      setRevDish('');
      setRevComment('');
      setMsg('Thanks! Your campus food review has been posted.');
      await loadData();
    } catch (err) {
      setMsg(err.message);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      {msg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
          {msg}
        </div>
      )}

      {/* Loyalty & Challenges Section */}
      {rewards && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-3xl bg-gradient-to-br from-campus-900 to-indigo-950 p-6 text-white shadow-lg">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-amber-300">
              <Award className="h-4 w-4" /> Student Loyalty Tier
            </p>
            <h2 className="mt-2 text-3xl font-extrabold">{rewards.loyalty_points} pts</h2>
            <p className="mt-1 text-sm font-semibold text-swiggy-500">
              {rewards.loyalty_tier} Tier • {rewards.next_tier_info}
            </p>
            <div className="mt-5 rounded-xl bg-white/10 p-3 text-xs">
              <p className="text-slate-300">Your Referral Code (+100 pts per friend)</p>
              <p className="mt-1 font-mono text-base font-extrabold tracking-widest text-white">
                {rewards.referral_code}
              </p>
            </div>
            {rewards.transactions?.length > 0 && (
              <div className="mt-4 space-y-1 border-t border-white/10 pt-3 text-[11px] text-slate-300">
                <p className="font-bold text-white">Recent Ledger:</p>
                {rewards.transactions.slice(0, 3).map((t) => (
                  <div key={t.id} className="flex justify-between">
                    <span className="truncate pr-2">{t.description}</span>
                    <span className="font-bold text-emerald-300">
                      {t.points > 0 ? `+${t.points}` : t.points}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Trophy className="h-4 w-4 text-swiggy-600" />
              Daily & Weekly Challenges
            </h3>
            <div className="space-y-3">
              {rewards.challenges.map((ch) => (
                <div key={ch.id} className="rounded-xl border border-slate-200 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{ch.title}</span>
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                      +{ch.reward_points} pts
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">{ch.description}</p>
                  <div className="mt-2 flex items-center justify-between">
                    <span className="font-semibold text-slate-700">
                      Progress: {ch.completed_orders}/{ch.target_orders}
                    </span>
                    {ch.can_claim && (
                      <button
                        onClick={() => handleClaim(ch.id)}
                        className="rounded-lg bg-emerald-600 px-2.5 py-1 font-bold text-white"
                      >
                        Claim Reward
                      </button>
                    )}
                    {ch.is_claimed && (
                      <span className="font-bold text-emerald-600">Claimed</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Gift className="h-4 w-4 text-swiggy-600" />
              Redeem Points & Campus Leaderboard
            </h3>
            <div className="space-y-2">
              {rewards.redeemable_coupons.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-xl bg-swiggy-50 px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-bold text-swiggy-700">{c.code}</p>
                    <p className="text-[11px] text-slate-600">{c.title}</p>
                  </div>
                  {c.user_status ? (
                    <span className="rounded-lg bg-emerald-100 px-2.5 py-1 font-bold uppercase text-emerald-700">
                      {c.user_status}
                    </span>
                  ) : (
                    <button
                      onClick={() => handleRedeem(c.id)}
                      className="rounded-lg bg-swiggy-500 px-2.5 py-1 font-bold text-white"
                    >
                      {c.points_cost} pts
                    </button>
                  )}
                </div>
              ))}
            </div>

            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="mb-2 text-xs font-bold text-slate-700">Top Campus Foodies</p>
              {leaderboard.slice(0, 5).map((l) => (
                <div key={l.rank} className="flex justify-between py-1 text-xs">
                  <span>
                    #{l.rank} <strong>{l.name}</strong> ({l.college})
                  </span>
                  <span className="font-bold text-swiggy-600">{l.loyalty_points} pts</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Campus Food Community & Student Reviews */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <MessageSquare className="h-5 w-5 text-swiggy-600" />
            Campus Food Community Feed
          </h2>

          {user && (
            <form onSubmit={handlePost} className="space-y-2 rounded-xl bg-slate-50 p-3">
              <div className="flex gap-2">
                <input
                  required
                  value={postTitle}
                  onChange={(e) => setPostTitle(e.target.value)}
                  placeholder="Share a deal alert, fest food stall, or review..."
                  className="flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs outline-none"
                />
                <select
                  value={postCategory}
                  onChange={(e) => setPostCategory(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-2 py-2 text-xs"
                >
                  <option value="deal_alert">Deal Alert</option>
                  <option value="campus_event">Campus Event</option>
                  <option value="food_share">Food Share</option>
                  <option value="review">Review</option>
                </select>
              </div>
              <textarea
                required
                rows={2}
                value={postContent}
                onChange={(e) => setPostContent(e.target.value)}
                placeholder="Write details for fellow campus students..."
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs outline-none"
              />
              <button
                type="submit"
                className="rounded-lg bg-campus-900 px-4 py-1.5 text-xs font-bold text-white"
              >
                Post to Campus
              </button>
            </form>
          )}

          <div className="space-y-3">
            {posts.map((p) => (
              <div key={p.id} className="rounded-xl border border-slate-200 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="rounded bg-swiggy-50 px-2 py-0.5 text-[10px] font-bold uppercase text-swiggy-700">
                    {p.category.replace('_', ' ')} • {p.college_name}
                  </span>
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => handleLike(p.id)}
                      className="flex items-center gap-1 font-semibold text-slate-500 hover:text-red-500"
                    >
                      <Heart className="h-3.5 w-3.5" /> {p.likes_count}
                    </button>
                    {user && (
                      <button
                        onClick={() => handleReportPost(p.id)}
                        title="Report inappropriate content"
                        className="text-slate-400 hover:text-amber-600"
                      >
                        <Flag className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
                <h3 className="mt-2 text-sm font-bold text-slate-900">{p.title}</h3>
                <p className="mt-1 text-slate-600">{p.content}</p>
                <p className="mt-2 text-[11px] text-slate-400">
                  Posted by {p.author_name} ({p.author_tier})
                </p>

                {p.comments?.length > 0 && (
                  <div className="mt-2.5 space-y-1 rounded-lg bg-slate-50 p-2.5">
                    {p.comments.map((c) => (
                      <p key={c.id} className="text-[11px] text-slate-700">
                        <strong>{c.author_name}:</strong> {c.content}
                      </p>
                    ))}
                  </div>
                )}

                {user && (
                  <div className="mt-2 flex gap-1.5">
                    <input
                      value={commentText[p.id] || ''}
                      onChange={(e) =>
                        setCommentText((prev) => ({ ...prev, [p.id]: e.target.value }))
                      }
                      placeholder="Write a comment..."
                      className="flex-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] outline-none"
                    />
                    <button
                      onClick={() => handleComment(p.id)}
                      className="rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] font-bold text-slate-700 hover:bg-slate-200"
                    >
                      Reply
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <Star className="h-5 w-5 text-amber-500" />
            Verified Student Restaurant Reviews
          </h2>

          {user && (
            <form onSubmit={handleReview} className="space-y-2 rounded-xl bg-slate-50 p-3">
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={revRestId}
                  onChange={(e) => setRevRestId(e.target.value)}
                  className="col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs"
                >
                  {restaurants.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
                <select
                  value={revRating}
                  onChange={(e) => setRevRating(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs"
                >
                  {[5, 4, 3, 2, 1].map((n) => (
                    <option key={n} value={n}>
                      {n} ★
                    </option>
                  ))}
                </select>
              </div>
              <input
                value={revDish}
                onChange={(e) => setRevDish(e.target.value)}
                placeholder="Recommended dish (e.g. Student Veg Thali)"
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
              />
              <textarea
                required
                rows={2}
                value={revComment}
                onChange={(e) => setRevComment(e.target.value)}
                placeholder="How was the value, taste, and pickup timing?"
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
              />
              <button
                type="submit"
                className="rounded-lg bg-swiggy-500 px-4 py-1.5 text-xs font-bold text-white"
              >
                Submit Review
              </button>
            </form>
          )}

          <div className="space-y-3">
            {reviews.map((r) => (
              <div key={r.id} className="rounded-xl border border-slate-200 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{r.restaurant_name}</span>
                  <span className="rounded bg-amber-50 px-2 py-0.5 font-bold text-amber-700">
                    {r.rating} ★
                  </span>
                </div>
                <p className="mt-1 text-slate-600">{r.comment}</p>
                <p className="mt-2 text-[11px] text-slate-400">
                  {r.user_name}
                  {r.recommended_dish ? ` • Top Pick: ${r.recommended_dish}` : ''}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
