"""Natural Language Query Processor using LangChain"""

from datetime import datetime, timedelta
from typing import Dict, Optional, Any
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field
import json

from src.models.bid import BidType
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


class SearchParameters(BaseModel):
    """
    Structured search intent extracted from natural language.

    In Phase 3 this acts as the Planner output that the Executor consumes.
    """
    keyword: Optional[str] = Field(None, description="Search keyword or terms")
    bid_type: Optional[str] = Field(None, description="Bid type: product, service, custom, all")
    date_from: Optional[str] = Field(None, description="Start date in DD-MM-YYYY format")
    date_to: Optional[str] = Field(None, description="End date in DD-MM-YYYY format")
    high_value_only: bool = Field(False, description="Filter for high value bids (>= 2 Cr)")
    department: Optional[str] = Field(None, description="Department or ministry name")
    max_results: Optional[int] = Field(None, description="Maximum number of results")


class QueryProcessor:
    """Process natural language queries into structured search parameters"""
    
    def __init__(self, llm):
        """
        Initialize query processor
        
        Args:
            llm: LangChain LLM instance
        """
        self.llm = llm
        self.parser = PydanticOutputParser(pydantic_object=SearchParameters)
        self._setup_prompt()
    
    def _setup_prompt(self):
        """Set up prompt template for query understanding"""
        prompt_template = """You are a helpful assistant that extracts search parameters from user queries about government tenders.

The user wants to search for tenders on the Government e Marketplace (GeM) website.

Extract the following information from the user's query:
- Keywords: What product/service/item they're looking for
- Bid Type: product, service, custom, or all (if not specified, use "all")
- Date Range: 
  - "next 30 days" means from today to 30 days from today
  - "this month" means from 1st of current month to last day of current month
  - "next month" means from 1st of next month to last day of next month
  - Relative dates should be converted to DD-MM-YYYY format
- High Value: Look for mentions of "high value", "above 2 crore", ">= 2 Cr", etc.
- Department: Ministry or department names mentioned
- Max Results: If user specifies a number, use that

Current date: {current_date}

User Query: {user_query}

{format_instructions}

Return the extracted parameters in the specified format. If a parameter is not mentioned, set it to null (for strings) or false (for booleans)."""

        self.prompt = PromptTemplate(
            template=prompt_template,
            input_variables=["user_query", "current_date"],
            partial_variables={"format_instructions": self.parser.get_format_instructions()}
        )
    
    def process_query(self, user_query: str) -> SearchParameters:
        """
        Process natural language query into structured parameters
        
        Args:
            user_query: Natural language search query
        
        Returns:
            SearchParameters object with extracted parameters
        """
        try:
            logger.info(f"Processing query: {user_query}")
            
            current_date = datetime.now().strftime("%d-%m-%Y")
            
            # Format prompt
            formatted_prompt = self.prompt.format(
                user_query=user_query,
                current_date=current_date
            )
            
            # Invoke LLM
            response = self.llm.invoke(formatted_prompt)
            
            # Extract content from response
            if hasattr(response, 'content'):
                content = response.content
            elif isinstance(response, str):
                content = response
            else:
                content = str(response)
            
            # Parse JSON from response
            try:
                # Try to extract JSON from the response
                if '```json' in content:
                    json_start = content.find('```json') + 7
                    json_end = content.find('```', json_start)
                    content = content[json_start:json_end].strip()
                elif '```' in content:
                    json_start = content.find('```') + 3
                    json_end = content.find('```', json_start)
                    content = content[json_start:json_end].strip()
                
                # Parse JSON
                data = json.loads(content)
                params = SearchParameters(**data)
            except (json.JSONDecodeError, KeyError) as e:
                logger.warning(f"Could not parse JSON, using parser: {e}")
                # Fallback: use the parser
                params = self.parser.parse(content)
            
            logger.info(f"Extracted parameters: {params}")
            return params
            
        except Exception as e:
            logger.error(f"Error processing query: {e}", exc_info=True)
            # Return default parameters on error
            return SearchParameters()
    
    def convert_to_agent_params(self, params: SearchParameters) -> Dict[str, Any]:
        """
        Convert SearchParameters to format expected by GEMSearchAgent
        
        Args:
            params: SearchParameters object
        
        Returns:
            Dictionary with agent-compatible parameters
        """
        agent_params = {}
        
        if params.keyword:
            agent_params["keyword"] = params.keyword
        
        if params.bid_type:
            # Map string to BidType enum
            bid_type_map = {
                "product": BidType.PRODUCT,
                "service": BidType.SERVICE,
                "custom": BidType.CUSTOM,
                "all": BidType.ALL
            }
            agent_params["bid_type"] = bid_type_map.get(params.bid_type.lower(), BidType.ALL)
        
        if params.date_from:
            agent_params["date_from"] = params.date_from
        
        if params.date_to:
            agent_params["date_to"] = params.date_to
        
        if params.high_value_only:
            agent_params["high_value_only"] = True
        
        if params.max_results:
            agent_params["max_results"] = params.max_results
        
        return agent_params

