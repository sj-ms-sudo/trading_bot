import logging
import sys
import time
from datetime import datetime
from typing import Dict, Optional, Union
import argparse
from decimal import Decimal, ROUND_DOWN

from binance import Client
from binance.exceptions import BinanceAPIException, BinanceOrderException
from binance.enums import *


class TradingBot:
    """Simplified Trading Bot for Binance Futures Testnet"""
    
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        """
        Initialize the trading bot
        
        Args:
            api_key: Binance API key
            api_secret: Binance API secret
            testnet: Whether to use testnet (default: True)
        """
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet
        
        # Setup logging
        self.setup_logging()
        
        # Initialize client
        try:
            self.client = Client(api_key, api_secret, testnet=testnet)
            # Set futures testnet URL
            if testnet:
                self.client.FUTURES_URL = 'https://testnet.binancefuture.com'
            
            logging.info("Trading Bot initialized successfully")
            logging.info(f"Testnet mode: {testnet}")
            
        except Exception as e:
            logging.error(f"Failed to initialize client: {e}")
            raise
    
    def setup_logging(self):
        """Setup logging configuration"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('trading_bot.log'),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def validate_symbol(self, symbol: str) -> bool:
        """Validate if symbol exists and is tradable"""
        try:
            exchange_info = self.client.futures_exchange_info()
            valid_symbols = [s['symbol'] for s in exchange_info['symbols']]
            return symbol.upper() in valid_symbols
        except Exception as e:
            logging.error(f"Error validating symbol {symbol}: {e}")
            return False
    
    def validate_quantity(self, symbol: str, quantity: float) -> bool:
        """Validate order quantity against symbol limits"""
        try:
            exchange_info = self.client.futures_exchange_info()
            symbol_info = next(s for s in exchange_info['symbols'] if s['symbol'] == symbol.upper())
            
            lot_size_filter = next(f for f in symbol_info['filters'] if f['filterType'] == 'LOT_SIZE')
            
            min_qty = float(lot_size_filter['minQty'])
            max_qty = float(lot_size_filter['maxQty'])
            step_size = float(lot_size_filter['stepSize'])
            
            # Check if quantity is within min/max bounds
            if not (min_qty <= quantity <= max_qty):
                logging.error(f"Quantity {quantity} outside allowed range [{min_qty}, {max_qty}]")
                return False
            
            # Check if quantity matches step size
            if (quantity / step_size) % 1 != 0:
                logging.error(f"Quantity {quantity} doesn't match step size {step_size}")
                return False
            
            return True
            
        except Exception as e:
            logging.error(f"Error validating quantity: {e}")
            return False
    
    def get_precision(self, symbol: str) -> Dict[str, int]:
        """Get price and quantity precision for a symbol"""
        try:
            exchange_info = self.client.futures_exchange_info()
            symbol_info = next(s for s in exchange_info['symbols'] if s['symbol'] == symbol.upper())
            
            lot_size_filter = next(f for f in symbol_info['filters'] if f['filterType'] == 'LOT_SIZE')
            price_filter = next(f for f in symbol_info['filters'] if f['filterType'] == 'PRICE_FILTER')
            
            step_size = lot_size_filter['stepSize']
            tick_size = price_filter['tickSize']
            
            # Calculate precision from step sizes
            qty_precision = len(step_size.rstrip('0').split('.')[-1]) if '.' in step_size else 0
            price_precision = len(tick_size.rstrip('0').split('.')[-1]) if '.' in tick_size else 0
            
            return {'quantity': qty_precision, 'price': price_precision}
            
        except Exception as e:
            logging.error(f"Error getting precision for {symbol}: {e}")
            return {'quantity': 2, 'price': 2}  # Default fallback
    
    def format_quantity(self, quantity: float, precision: int) -> float:
        """Format quantity to proper precision"""
        return float(Decimal(str(quantity)).quantize(Decimal(f'1.{ "0" * precision }'), rounding=ROUND_DOWN))
    
    def place_market_order(self, symbol: str, side: str, quantity: float) -> Dict:
        """
        Place a market order
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            side: 'BUY' or 'SELL'
            quantity: Order quantity
            
        Returns:
            Order response dictionary
        """
        try:
            logging.info(f"Placing market order: {side} {quantity} {symbol}")
            
            # Validate inputs
            if not self.validate_symbol(symbol):
                raise ValueError(f"Invalid symbol: {symbol}")
            
            symbol = symbol.upper()
            side = side.upper()
            
            if side not in ['BUY', 'SELL']:
                raise ValueError("Side must be 'BUY' or 'SELL'")
            
            precision = self.get_precision(symbol)
            quantity = self.format_quantity(quantity, precision['quantity'])
            
            if not self.validate_quantity(symbol, quantity):
                raise ValueError(f"Invalid quantity: {quantity}")
            
            # Place order
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side,
                type=Client.FUTURE_ORDER_TYPE_MARKET,
                quantity=quantity
            )
            
            logging.info(f"Market order placed successfully: {order}")
            return order
            
        except BinanceAPIException as e:
            logging.error(f"Binance API error placing market order: {e}")
            raise
        except BinanceOrderException as e:
            logging.error(f"Binance order error placing market order: {e}")
            raise
        except Exception as e:
            logging.error(f"Unexpected error placing market order: {e}")
            raise
    
    def place_limit_order(self, symbol: str, side: str, quantity: float, price: float, 
                         time_in_force: str = 'GTC') -> Dict:
        """
        Place a limit order
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            side: 'BUY' or 'SELL'
            quantity: Order quantity
            price: Limit price
            time_in_force: Order time in force (default: 'GTC')
            
        Returns:
            Order response dictionary
        """
        try:
            logging.info(f"Placing limit order: {side} {quantity} {symbol} @ {price}")
            
            # Validate inputs
            if not self.validate_symbol(symbol):
                raise ValueError(f"Invalid symbol: {symbol}")
            
            symbol = symbol.upper()
            side = side.upper()
            
            if side not in ['BUY', 'SELL']:
                raise ValueError("Side must be 'BUY' or 'SELL'")
            
            precision = self.get_precision(symbol)
            quantity = self.format_quantity(quantity, precision['quantity'])
            price = float(Decimal(str(price)).quantize(Decimal(f'1.{ "0" * precision["price"] }'), rounding=ROUND_DOWN))
            
            if not self.validate_quantity(symbol, quantity):
                raise ValueError(f"Invalid quantity: {quantity}")
            
            # Place order
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side,
                type=Client.FUTURE_ORDER_TYPE_LIMIT,
                quantity=quantity,
                price=price,
                timeInForce=time_in_force
            )
            
            logging.info(f"Limit order placed successfully: {order}")
            return order
            
        except BinanceAPIException as e:
            logging.error(f"Binance API error placing limit order: {e}")
            raise
        except BinanceOrderException as e:
            logging.error(f"Binance order error placing limit order: {e}")
            raise
        except Exception as e:
            logging.error(f"Unexpected error placing limit order: {e}")
            raise
    
    def place_stop_limit_order(self, symbol: str, side: str, quantity: float, 
                              price: float, stop_price: float, time_in_force: str = 'GTC') -> Dict:
        """
        Place a stop-limit order
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            side: 'BUY' or 'SELL'
            quantity: Order quantity
            price: Limit price
            stop_price: Stop price
            time_in_force: Order time in force (default: 'GTC')
            
        Returns:
            Order response dictionary
        """
        try:
            logging.info(f"Placing stop-limit order: {side} {quantity} {symbol} @ {price} (stop: {stop_price})")
            
            # Validate inputs
            if not self.validate_symbol(symbol):
                raise ValueError(f"Invalid symbol: {symbol}")
            
            symbol = symbol.upper()
            side = side.upper()
            
            if side not in ['BUY', 'SELL']:
                raise ValueError("Side must be 'BUY' or 'SELL'")
            
            precision = self.get_precision(symbol)
            quantity = self.format_quantity(quantity, precision['quantity'])
            price = float(Decimal(str(price)).quantize(Decimal(f'1.{ "0" * precision["price"] }'), rounding=ROUND_DOWN))
            stop_price = float(Decimal(str(stop_price)).quantize(Decimal(f'1.{ "0" * precision["price"] }'), rounding=ROUND_DOWN))
            
            if not self.validate_quantity(symbol, quantity):
                raise ValueError(f"Invalid quantity: {quantity}")
            
            # Place order
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side,
                type=Client.FUTURE_ORDER_TYPE_STOP,
                quantity=quantity,
                price=price,
                stopPrice=stop_price,
                timeInForce=time_in_force
            )
            
            logging.info(f"Stop-limit order placed successfully: {order}")
            return order
            
        except BinanceAPIException as e:
            logging.error(f"Binance API error placing stop-limit order: {e}")
            raise
        except BinanceOrderException as e:
            logging.error(f"Binance order error placing stop-limit order: {e}")
            raise
        except Exception as e:
            logging.error(f"Unexpected error placing stop-limit order: {e}")
            raise
    
    def cancel_order(self, symbol: str, order_id: int) -> Dict:
        """
        Cancel an existing order
        
        Args:
            symbol: Trading pair
            order_id: Order ID to cancel
            
        Returns:
            Cancellation response
        """
        try:
            logging.info(f"Cancelling order {order_id} for {symbol}")
            
            result = self.client.futures_cancel_order(
                symbol=symbol.upper(),
                orderId=order_id
            )
            
            logging.info(f"Order cancelled successfully: {result}")
            return result
            
        except Exception as e:
            logging.error(f"Error cancelling order {order_id}: {e}")
            raise
    
    def get_order_status(self, symbol: str, order_id: int) -> Dict:
        """
        Get order status
        
        Args:
            symbol: Trading pair
            order_id: Order ID
            
        Returns:
            Order status information
        """
        try:
            order_status = self.client.futures_get_order(
                symbol=symbol.upper(),
                orderId=order_id
            )
            
            logging.info(f"Order status: {order_status}")
            return order_status
            
        except Exception as e:
            logging.error(f"Error getting order status {order_id}: {e}")
            raise
    
    def get_account_balance(self) -> Dict:
        """Get futures account balance"""
        try:
            account = self.client.futures_account()
            balances = {}
            
            for asset in account['assets']:
                if float(asset['walletBalance']) != 0:
                    balances[asset['asset']] = {
                        'wallet_balance': float(asset['walletBalance']),
                        'available_balance': float(asset['availableBalance']),
                        'unrealized_pnl': float(asset['unrealizedProfit'])
                    }
            
            return balances
            
        except Exception as e:
            logging.error(f"Error getting account balance: {e}")
            raise


def main():
    """Main CLI interface for the trading bot"""
    parser = argparse.ArgumentParser(description='Binance Futures Trading Bot')
    
    # Required arguments
    parser.add_argument('--api-key', required=True, help='Binance API Key')
    parser.add_argument('--api-secret', required=True, help='Binance API Secret')
    
    # Order arguments
    parser.add_argument('--symbol', required=True, help='Trading symbol (e.g., BTCUSDT)')
    parser.add_argument('--side', required=True, choices=['BUY', 'SELL'], help='Order side')
    parser.add_argument('--quantity', type=float, required=True, help='Order quantity')
    parser.add_argument('--order-type', required=True, choices=['MARKET', 'LIMIT', 'STOP_LIMIT'], 
                       help='Order type')
    
    # Optional arguments
    parser.add_argument('--price', type=float, help='Limit price (for LIMIT and STOP_LIMIT orders)')
    parser.add_argument('--stop-price', type=float, help='Stop price (for STOP_LIMIT orders)')
    parser.add_argument('--time-in-force', default='GTC', choices=['GTC', 'IOC', 'FOK'], 
                       help='Time in force (default: GTC)')
    
    # Additional commands
    parser.add_argument('--cancel-order', type=int, help='Cancel specific order by ID')
    parser.add_argument('--order-status', type=int, help='Check status of specific order')
    parser.add_argument('--balance', action='store_true', help='Check account balance')
    
    args = parser.parse_args()
    
    try:
        # Initialize bot
        bot = TradingBot(args.api_key, args.api_secret, testnet=True)
        
        # Handle different commands
        if args.balance:
            balance = bot.get_account_balance()
            print("\nAccount Balance:")
            for asset, info in balance.items():
                print(f"{asset}: Wallet={info['wallet_balance']:.6f}, "
                      f"Available={info['available_balance']:.6f}, "
                      f"Unrealized PnL={info['unrealized_pnl']:.6f}")
        
        elif args.cancel_order:
            result = bot.cancel_order(args.symbol, args.cancel_order)
            print(f"Order cancelled: {result}")
        
        elif args.order_status:
            status = bot.get_order_status(args.symbol, args.order_status)
            print(f"Order status: {status}")
        
        else:
            # Place new order
            if args.order_type == 'MARKET':
                order = bot.place_market_order(
                    symbol=args.symbol,
                    side=args.side,
                    quantity=args.quantity
                )
            
            elif args.order_type == 'LIMIT':
                if not args.price:
                    parser.error("--price is required for LIMIT orders")
                
                order = bot.place_limit_order(
                    symbol=args.symbol,
                    side=args.side,
                    quantity=args.quantity,
                    price=args.price,
                    time_in_force=args.time_in_force
                )
            
            elif args.order_type == 'STOP_LIMIT':
                if not args.price:
                    parser.error("--price is required for STOP_LIMIT orders")
                if not args.stop_price:
                    parser.error("--stop-price is required for STOP_LIMIT orders")
                
                order = bot.place_stop_limit_order(
                    symbol=args.symbol,
                    side=args.side,
                    quantity=args.quantity,
                    price=args.price,
                    stop_price=args.stop_price,
                    time_in_force=args.time_in_force
                )
            
            print(f"\nOrder placed successfully!")
            print(f"Order ID: {order['orderId']}")
            print(f"Symbol: {order['symbol']}")
            print(f"Side: {order['side']}")
            print(f"Type: {order['type']}")
            print(f"Quantity: {order['origQty']}")
            print(f"Status: {order['status']}")
            
            if 'price' in order:
                print(f"Price: {order.get('price', 'N/A')}")
            if 'stopPrice' in order:
                print(f"Stop Price: {order.get('stopPrice', 'N/A')}")
    
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()