from pydantic import BaseModel, Field


class Answer(BaseModel):
    answer:str = Field(description="The answer that is needed for the user question")
    # coversation:bool =  Field(description="""This is an indicator to know if the coversation should
    #                           still continue or not. If the agent has made the decision about the refund, 
    #                           this shoul be false. If the conversation still needs more talk the this should be true.""", 
    #                           default=True)
