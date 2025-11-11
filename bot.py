import requests
import hashlib
import hmac
import time
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import sys
import random

# ==================== CONFIGURATION ====================
class Config:
    BASE_URL = "https://mock-api.roostoo.com"
    API_KEY = "d6X0oW8vN3cY1tQ4bS7mP2eJ5kKH9rA1nF6uM4sC8pL2gV7wTOLB5yK3xl9jZ5qR"
    SECRET_KEY = "j8Y2xL7wWF3bR6kCOnT5vM10H4uS9qA2gP7zl0LD5mE1wB6tN3sX8pJOyV4fK9c"
    
    # Trading parameters
    INITIAL_BALANCE = 10000
    RISK_PER_TRADE = 0.02
    MAX_POSITION_SIZE = 0.15
    STOP_LOSS = 0.02
    TAKE_PROFIT = 0.05
    
    # Trading pairs
    TRADING_PAIRS = ["BTC/USD", "ETH/USD", "BNB/USD"]
    MAIN_SYMBOL = "BTC/USD"
    
    # API settings
    REQUEST_TIMEOUT = 10
    RETRY_ATTEMPTS = 3

# ==================== LOGGING SETUP ====================
def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('roostoo_bot.log', encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger('RoostooBot')

logger = setup_logging()

# ==================== ENHANCED API CLIENT ====================
class RoostooAPI:
    def __init__(self):
        self.base_url = Config.BASE_URL
        self.api_key = Config.API_KEY
        self.secret_key = Config.SECRET_KEY
        self.session = requests.Session()
        
    def _get_timestamp(self) -> str:
        return str(int(time.time() * 1000))
    
    def _generate_signature(self, params: Dict) -> Tuple[str, str]:
        sorted_keys = sorted(params.keys())
        query_string = "&".join([f"{k}={params[k]}" for k in sorted_keys])
        signature = hmac.new(
            self.secret_key.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return signature, query_string
    
    def _make_request(self, endpoint: str, method: str = "GET", params: Dict = None, retry_count: int = 0) -> Dict:
        if params is None:
            params = {}
        
        params["timestamp"] = self._get_timestamp()
        signature, total_params = self._generate_signature(params)
        
        headers = {
            "RST-API-KEY": self.api_key,
            "MSG-SIGNATURE": signature,
            "User-Agent": "RoostooHackathonBot/1.0"
        }
        
        url = self.base_url + endpoint
        
        try:
            if method.upper() == "GET":
                response = self.session.get(url, params=params, headers=headers, timeout=Config.REQUEST_TIMEOUT)
            else:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                response = self.session.post(url, headers=headers, data=total_params, timeout=Config.REQUEST_TIMEOUT)
            
            if response.status_code == 200:
                result = response.json()
                if result.get("Success", False):
                    return result
                else:
                    error_msg = result.get('ErrMsg', 'Unknown error')
                    logger.warning(f"API returned Success=false: {error_msg}")
                    if "timestamp" in error_msg.lower() and retry_count < Config.RETRY_ATTEMPTS:
                        time.sleep(1)
                        return self._make_request(endpoint, method, params, retry_count + 1)
                    return result
            else:
                logger.error(f"HTTP Error {response.status_code}")
                return {"Success": False, "ErrMsg": f"HTTP {response.status_code}"}
                
        except requests.exceptions.Timeout:
            logger.error("API request timeout")
            if retry_count < Config.RETRY_ATTEMPTS:
                time.sleep(2)
                return self._make_request(endpoint, method, params, retry_count + 1)
            return {"Success": False, "ErrMsg": "Request timeout"}
        except Exception as e:
            logger.error(f"Request failed: {e}")
            return {"Success": False, "ErrMsg": str(e)}
    
    # Public APIs
    def get_server_time(self) -> Dict:
        try:
            response = self.session.get(self.base_url + "/v3/serverTime", timeout=5)
            return response.json()
        except Exception as e:
            logger.error(f"Failed to get server time: {e}")
            return {}
    
    def get_exchange_info(self) -> Dict:
        try:
            response = self.session.get(self.base_url + "/v3/exchangeInfo", timeout=5)
            return response.json()
        except Exception as e:
            logger.error(f"Failed to get exchange info: {e}")
            return {}
    
    def get_ticker(self, pair: str = None) -> Dict:
        params = {}
        if pair:
            params["pair"] = pair
        return self._make_request("/v3/ticker", "GET", params)
    
    # Private APIs
    def get_balance(self) -> Dict:
        return self._make_request("/v3/balance", "GET")
    
    def get_pending_count(self) -> Dict:
        return self._make_request("/v3/pending_count", "GET")
    
    def place_order(self, pair: str, side: str, quantity: float, 
                   order_type: str = "MARKET", price: float = None) -> Dict:
        params = {
            "pair": pair,
            "side": side.upper(),
            "type": order_type.upper(),
            "quantity": str(quantity)
        }
        
        if order_type.upper() == "LIMIT" and price is not None:
            params["price"] = str(price)
        
        return self._make_request("/v3/place_order", "POST", params)
    
    def query_orders(self, order_id: str = None, pair: str = None, 
                    pending_only: bool = False, limit: int = 100) -> Dict:
        params = {}
        if order_id:
            params["order_id"] = order_id
        elif pair:
            params["pair"] = pair
            if pending_only:
                params["pending_only"] = "TRUE"
        
        if limit != 100:
            params["limit"] = str(limit)
            
        return self._make_request("/v3/query_order", "POST", params)
    
    def cancel_order(self, order_id: str = None, pair: str = None) -> Dict:
        params = {}
        if order_id:
            params["order_id"] = order_id
        elif pair:
            params["pair"] = pair
        return self._make_request("/v3/cancel_order", "POST", params)

# ==================== ADVANCED TRADING STRATEGIES ====================
class AdvancedTradingStrategies:
    def __init__(self):
        self.price_history = {}
        self.volume_history = {}
        self.strategy_performance = {}
        
    def update_market_data(self, pair: str, ticker_data: Dict):
        if pair not in self.price_history:
            self.price_history[pair] = []
            self.volume_history[pair] = []
            
        if ticker_data and 'LastPrice' in ticker_data:
            self.price_history[pair].append(ticker_data['LastPrice'])
            self.volume_history[pair].append(ticker_data.get('CoinTradeValue', 0))
            
            if len(self.price_history[pair]) > 100:
                self.price_history[pair].pop(0)
            if len(self.volume_history[pair]) > 100:
                self.volume_history[pair].pop(0)
    
    def momentum_strategy(self, pair: str) -> str:
        if pair not in self.price_history or len(self.price_history[pair]) < 20:
            return "HOLD"
            
        prices = self.price_history[pair]
        
        # Calculate multiple moving averages
        sma_5 = sum(prices[-5:]) / 5
        sma_10 = sum(prices[-10:]) / 10
        sma_20 = sum(prices[-20:]) / 20
        
        # Momentum calculation
        current_price = prices[-1]
        price_5_periods_ago = prices[-6] if len(prices) > 5 else prices[0]
        momentum = (current_price - price_5_periods_ago) / price_5_periods_ago
        
        # Volume confirmation
        volumes = self.volume_history[pair]
        if len(volumes) >= 10:
            avg_volume = sum(volumes[-10:]) / 10
            current_volume = volumes[-1] if volumes else 0
            volume_boost = current_volume > avg_volume * 1.2
        else:
            volume_boost = False
        
        # Strong bullish signal
        if sma_5 > sma_10 > sma_20 and momentum > 0.01 and volume_boost:
            return "BUY"
        # Strong bearish signal
        elif sma_5 < sma_10 < sma_20 and momentum < -0.01 and volume_boost:
            return "SELL"
            
        return "HOLD"
    
    def mean_reversion_strategy(self, pair: str) -> str:
        if pair not in self.price_history or len(self.price_history[pair]) < 30:
            return "HOLD"
            
        prices = self.price_history[pair][-30:]
        current_price = prices[-1]
        
        # Calculate Bollinger Bands
        middle_band = sum(prices) / len(prices)
        std_dev = (sum((p - middle_band) ** 2 for p in prices) / len(prices)) ** 0.5
        upper_band = middle_band + 2 * std_dev
        lower_band = middle_band - 2 * std_dev
        
        # RSI calculation
        gains = [max(0, prices[i] - prices[i-1]) for i in range(1, len(prices))]
        losses = [max(0, prices[i-1] - prices[i]) for i in range(1, len(prices))]
        
        avg_gain = sum(gains[-14:]) / 14 if len(gains) >= 14 else 1
        avg_loss = sum(losses[-14:]) / 14 if len(losses) >= 14 else 1
        rsi = 100 - (100 / (1 + (avg_gain / avg_loss)))
        
        # Mean reversion signals
        if current_price <= lower_band and rsi < 30:
            return "BUY"
        elif current_price >= upper_band and rsi > 70:
            return "SELL"
            
        return "HOLD"
    
    def volatility_breakout_strategy(self, pair: str) -> str:
        if pair not in self.price_history or len(self.price_history[pair]) < 20:
            return "HOLD"
            
        prices = self.price_history[pair]
        current_price = prices[-1]
        
        # Calculate volatility (ATR-like)
        true_ranges = []
        for i in range(1, min(20, len(prices))):
            high_low = abs(prices[i] - prices[i-1])
            true_ranges.append(high_low)
        
        avg_true_range = sum(true_ranges) / len(true_ranges) if true_ranges else 0
        
        # Breakout detection
        if avg_true_range > 0:
            volatility_ratio = avg_true_range / current_price
            
            # High volatility breakout
            if volatility_ratio > 0.02:  # 2% daily volatility
                if current_price > max(prices[-10:-1]) and len(prices) >= 10:
                    return "BUY"
                elif current_price < min(prices[-10:-1]) and len(prices) >= 10:
                    return "SELL"
                    
        return "HOLD"

# ==================== RISK MANAGEMENT ====================
class AdvancedRiskManager:
    def __init__(self):
        self.trade_history = []
        self.daily_pnl = 0
        self.max_daily_loss = Config.INITIAL_BALANCE * 0.05  # 5% max daily loss
        
    def calculate_position_size(self, balance: float, current_price: float, volatility: float = 0.02) -> float:
        base_size = balance * Config.MAX_POSITION_SIZE
        
        # Adjust for volatility - smaller positions in high volatility
        volatility_adjustment = max(0.5, min(1.5, 0.02 / max(volatility, 0.005)))
        adjusted_size = base_size * volatility_adjustment
        
        position_size = adjusted_size / current_price
        return min(position_size, adjusted_size)
    
    def should_enter_trade(self, signal: str, current_balance: Dict, pair: str) -> bool:
        usd_balance = current_balance.get('USD', {}).get('Free', 0)
        
        # Check sufficient balance
        if usd_balance < 10:
            return False
            
        # Check daily loss limit
        if self.daily_pnl < -self.max_daily_loss:
            logger.warning("Daily loss limit reached. Stopping trading.")
            return False
            
        # Check if already holding this pair
        coin = pair.split('/')[0]
        current_holding = current_balance.get(coin, {}).get('Free', 0)
        
        if signal == "BUY" and current_holding > 0:
            # Already holding this coin, consider averaging or waiting
            return False
            
        return True
    
    def record_trade(self, trade_data: Dict):
        self.trade_history.append({
            'timestamp': datetime.now().isoformat(),
            **trade_data
        })
        
        # Update daily P&L
        if 'profit_loss' in trade_data:
            self.daily_pnl += trade_data['profit_loss']
        
        # Save trade history
        with open('trade_history.json', 'w', encoding='utf-8') as f:
            json.dump(self.trade_history, f, indent=2, ensure_ascii=False)

# ==================== COMPETITION WINNING BOT ====================
class CompetitionTradingBot:
    def __init__(self):
        self.api = RoostooAPI()
        self.strategies = AdvancedTradingStrategies()
        self.risk_manager = AdvancedRiskManager()
        self.is_running = False
        
        # Performance tracking
        self.performance = {
            'total_trades': 0,
            'winning_trades': 0,
            'total_pnl': 0,
            'sharpe_ratio': 0,
            'max_drawdown': 0
        }
        
        # Strategy weights (adaptive)
        self.strategy_weights = {
            'momentum': 0.4,
            'mean_reversion': 0.3,
            'volatility_breakout': 0.3
        }
        
        logger.info("Competition Trading Bot Initialized")
    
    def test_connections(self) -> bool:
        logger.info("Testing API connections...")
        
        tests = [
            ("Server Time", self.api.get_server_time),
            ("Exchange Info", self.api.get_exchange_info),
            ("Balance", self.api.get_balance),
        ]
        
        success_count = 0
        for test_name, test_func in tests:
            try:
                result = test_func()
                if result:
                    logger.info(f"SUCCESS: {test_name}")
                    success_count += 1
                else:
                    logger.error(f"FAILED: {test_name}")
            except Exception as e:
                logger.error(f"ERROR: {test_name} - {e}")
        
        return success_count == len(tests)
    
    def get_combined_signal(self, pair: str, ticker_data: Dict) -> Tuple[str, float]:
        self.strategies.update_market_data(pair, ticker_data)
        
        signals = {}
        signals['momentum'] = self.strategies.momentum_strategy(pair)
        signals['mean_reversion'] = self.strategies.mean_reversion_strategy(pair)
        signals['volatility_breakout'] = self.strategies.volatility_breakout_strategy(pair)
        
        # Calculate signal strength
        signal_strength = 0
        buy_votes = 0
        sell_votes = 0
        
        for strategy, signal in signals.items():
            weight = self.strategy_weights[strategy]
            if signal == "BUY":
                signal_strength += weight
                buy_votes += 1
            elif signal == "SELL":
                signal_strength -= weight
                sell_votes += 1
        
        # Determine final signal
        if signal_strength > 0.3 and buy_votes >= 2:
            return "BUY", signal_strength
        elif signal_strength < -0.3 and sell_votes >= 2:
            return "SELL", abs(signal_strength)
        else:
            return "HOLD", 0
    
    def execute_trading_cycle(self):
        try:
            # Get account balance
            balance_data = self.api.get_balance()
            if not balance_data.get('Success', False):
                return
            
            # Get market data for all pairs
            current_prices = {}
            for pair in Config.TRADING_PAIRS:
                ticker_data = self.api.get_ticker(pair)
                if ticker_data and ticker_data.get('Success', False):
                    pair_data = ticker_data.get('Data', {}).get(pair, {})
                    current_prices[pair] = pair_data.get('LastPrice', 0)
                    
                    # Get combined trading signal
                    signal, strength = self.get_combined_signal(pair, pair_data)
                    
                    # Risk management check
                    if not self.risk_manager.should_enter_trade(signal, balance_data.get('Wallet', {}), pair):
                        continue
                    
                    # Execute trades based on signal strength
                    if signal == "BUY" and strength > 0.5:
                        usd_balance = balance_data.get('Wallet', {}).get('USD', {}).get('Free', 0)
                        if usd_balance > 50:  # Minimum trade size
                            # Calculate position size with volatility adjustment
                            volatility = self.calculate_volatility(pair)
                            position_size = self.risk_manager.calculate_position_size(
                                usd_balance, current_prices[pair], volatility
                            )
                            
                            # Execute market order
                            order_result = self.api.place_order(pair, "BUY", position_size, "MARKET")
                            
                            if order_result and order_result.get('Success', False):
                                self.performance['total_trades'] += 1
                                logger.info(f"BUY Order: {position_size:.6f} {pair} at ${current_prices[pair]:.2f}")
                                
                                self.risk_manager.record_trade({
                                    'pair': pair,
                                    'action': 'BUY',
                                    'quantity': position_size,
                                    'price': current_prices[pair],
                                    'signal_strength': strength
                                })
                    
                    elif signal == "SELL" and strength > 0.5:
                        coin = pair.split('/')[0]
                        coin_balance = balance_data.get('Wallet', {}).get(coin, {}).get('Free', 0)
                        
                        if coin_balance > 0:
                            order_result = self.api.place_order(pair, "SELL", coin_balance, "MARKET")
                            
                            if order_result and order_result.get('Success', False):
                                self.performance['total_trades'] += 1
                                logger.info(f"SELL Order: {coin_balance:.6f} {pair} at ${current_prices[pair]:.2f}")
                                
                                self.risk_manager.record_trade({
                                    'pair': pair,
                                    'action': 'SELL', 
                                    'quantity': coin_balance,
                                    'price': current_prices[pair],
                                    'signal_strength': strength
                                })
            
            # Log performance
            self.log_performance(balance_data, current_prices)
            
        except Exception as e:
            logger.error(f"Trading cycle error: {e}")
    
    def calculate_volatility(self, pair: str) -> float:
        if pair not in self.strategies.price_history or len(self.strategies.price_history[pair]) < 10:
            return 0.02  # Default volatility
            
        prices = self.strategies.price_history[pair][-10:]
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        return np.std(returns) if returns else 0.02
    
    def log_performance(self, balance_data: Dict, current_prices: Dict):
        portfolio_value = 0
        wallet = balance_data.get('Wallet', {})
        
        for asset, info in wallet.items():
            free_balance = info.get('Free', 0)
            if asset == 'USD':
                portfolio_value += free_balance
            elif asset + '/USD' in current_prices:
                portfolio_value += free_balance * current_prices[asset + '/USD']
        
        logger.info(f"Portfolio: ${portfolio_value:.2f} | Trades: {self.performance['total_trades']}")
    
    def run(self, interval: int = 30):
        if not self.test_connections():
            logger.error("API connection test failed")
            return
        
        self.is_running = True
        logger.info(f"Starting competition bot (Interval: {interval}s)")
        
        cycle_count = 0
        try:
            while self.is_running:
                cycle_count += 1
                if cycle_count % 10 == 0:
                    logger.info(f"Trading cycle #{cycle_count}")
                
                self.execute_trading_cycle()
                time.sleep(interval)
                
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
        except Exception as e:
            logger.error(f"Bot error: {e}")
        finally:
            self.is_running = False
            self.print_final_report()
    
    def print_final_report(self):
        logger.info("=" * 50)
        logger.info("FINAL TRADING REPORT")
        logger.info("=" * 50)
        logger.info(f"Total Trades: {self.performance['total_trades']}")
        logger.info("Trading completed")
        logger.info("=" * 50)

# ==================== MAIN EXECUTION ====================
def main():
    logger.info("Roostoo Hackathon Trading Bot")
    logger.info(f"API URL: {Config.BASE_URL}")
    
    try:
        bot = CompetitionTradingBot()
        bot.run(interval=30)
    except Exception as e:
        logger.error(f"Failed to start bot: {e}")

if __name__ == "__main__":
    main()
